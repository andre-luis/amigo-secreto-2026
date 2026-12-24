import re
import threading
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import (
    Assignment,
    Clue,
    Member,
    MemberStatus,
    MessageKind,
    MessageLog,
    MessageStatus,
    utcnow,
)
from app.senders.base import (
    TEMPLATE_CONFIRMACAO_FINAL,
    TEMPLATE_CONFIRMAR_CADASTRO,
    TEMPLATE_RESULTADO_SORTEIO,
    MessageSender,
    SendResult,
)
from app.services.chat import is_chat_open

# Evita dois envios em massa simultâneos (o backend roda com um único processo).
_batch_lock = threading.Lock()

_SUCCESS = (MessageStatus.SENT.value, MessageStatus.DELIVERED.value, MessageStatus.READ.value)


def sanitize_param(text: str) -> str:
    """Parâmetros de template não aceitam quebras de linha, tabs nem espaços repetidos."""
    return re.sub(r"\s+", " ", text).strip()


def _log_send(
    db: Session, member: Member, kind: MessageKind, send: Callable[[], SendResult]
) -> MessageLog:
    log = MessageLog(member_id=member.id, kind=kind.value, status=MessageStatus.QUEUED.value)
    db.add(log)
    db.flush()
    try:
        result = send()
    except Exception as exc:  # um provedor com defeito não pode derrubar a requisição
        result = SendResult(ok=False, error=f"exceção: {exc.__class__.__name__}")

    if result.ok:
        log.status = MessageStatus.SENT.value
        log.provider_message_id = result.provider_message_id
    else:
        log.status = MessageStatus.FAILED.value
        log.error = (result.error or "falha desconhecida")[:255]
    db.commit()
    return log


def _send_and_log(
    db: Session,
    sender: MessageSender,
    member: Member,
    kind: MessageKind,
    template: str,
    params: list[str],
    button_token: str | None = None,
) -> MessageLog:
    return _log_send(
        db,
        member,
        kind,
        lambda: sender.send_template(
            member.phone, template, [sanitize_param(p) for p in params], button_token
        ),
    )


def _send_text_and_log(
    db: Session, sender: MessageSender, member: Member, kind: MessageKind, body: str
) -> MessageLog:
    return _log_send(db, member, kind, lambda: sender.send_text(member.phone, body))


def send_join_confirmation(db: Session, sender: MessageSender, member: Member) -> bool:
    log = _send_and_log(
        db,
        sender,
        member,
        MessageKind.JOIN_CONFIRMATION,
        TEMPLATE_CONFIRMAR_CADASTRO,
        [member.name],
        member.join_token,
    )
    return log.status == MessageStatus.SENT.value


class _BatchGuard:
    def __enter__(self) -> None:
        if not _batch_lock.acquire(blocking=False):
            raise AppError(409, "SEND_IN_PROGRESS", "Já existe um envio em andamento.")

    def __exit__(self, *_exc: object) -> None:
        _batch_lock.release()


def send_draw_messages(db: Session, sender: MessageSender) -> tuple[int, int]:
    """Envia o resultado a quem está `drawed`. Devolve (enviadas, falhas)."""
    with _BatchGuard():
        members = db.scalars(
            select(Member).where(Member.status == MemberStatus.DRAWED.value).order_by(Member.id)
        ).all()
        sent = failed = 0
        for member in members:
            assignment = db.get(Assignment, member.id)
            receiver = db.get(Member, assignment.receiver_id) if assignment else None
            if receiver is None or member.draw_token is None:
                failed += 1
                continue
            log = _send_and_log(
                db,
                sender,
                member,
                MessageKind.DRAW_RESULT,
                TEMPLATE_RESULTADO_SORTEIO,
                [member.name, receiver.name, receiver.gift_ideas],
                member.draw_token,
            )
            if log.status == MessageStatus.SENT.value:
                member.status = MemberStatus.MSG_SENT.value
                member.msg_sent_at = utcnow()
                db.commit()
                sent += 1
            else:
                failed += 1
        return sent, failed


def send_final_messages(db: Session, sender: MessageSender) -> tuple[int, int]:
    """Envia a confirmação final a quem ainda não a recebeu. Devolve (enviadas, falhas)."""
    with _BatchGuard():
        members = db.scalars(
            select(Member)
            .where(Member.status == MemberStatus.MSG_ACCEPTED.value)
            .order_by(Member.id)
        ).all()
        already = set(
            db.scalars(
                select(MessageLog.member_id).where(
                    MessageLog.kind == MessageKind.FINAL.value, MessageLog.status.in_(_SUCCESS)
                )
            )
        )
        sent = failed = 0
        for member in members:
            if member.id in already:
                continue
            log = _send_and_log(
                db, sender, member, MessageKind.FINAL, TEMPLATE_CONFIRMACAO_FINAL, [member.name]
            )
            if log.status == MessageStatus.SENT.value:
                sent += 1
            else:
                failed += 1
        return sent, failed


CLUE_REQUEST_TEXT = (
    "Olá, {name}! Mande uma pista para o seu amigo secreto: escreva aqui no WhatsApp. 🎁"
)
CLUE_ACK_TEXT = (
    "Recebi sua pista! Vou entregá-la ao seu amigo daqui a alguns minutos, "
    "assim que ele também tiver enviado a pista dele."
)
CLUE_DELIVERY_TEXT = "Seu amigo secreto escreveu isso: {text}"

MAX_CLUE_ATTEMPTS = 10
MAX_REQUEST_FAILURES = 5
RETRY_DELAY = timedelta(seconds=60)


def _request_blocked(db: Session, member: Member, now: datetime) -> bool:
    """Evita repetir a cada ciclo um pedido que está falhando."""
    failures = db.scalars(
        select(MessageLog)
        .where(
            MessageLog.member_id == member.id,
            MessageLog.kind == MessageKind.CLUE_REQUEST.value,
            MessageLog.status == MessageStatus.FAILED.value,
        )
        .order_by(MessageLog.id.desc())
    ).all()
    return len(failures) >= MAX_REQUEST_FAILURES or bool(
        failures and now - failures[0].created_at < RETRY_DELAY
    )


def _request_clues(db: Session, sender: MessageSender, now: datetime) -> None:
    """Pede a pista a quem escreveu ao número depois do sorteio e ainda não foi pedido."""
    candidates = db.scalars(
        select(Member)
        .where(
            Member.drawn_at.is_not(None),
            Member.clue_request_sent_at.is_(None),
            Member.last_inbound_at.is_not(None),
        )
        .order_by(Member.id)
    ).all()
    for member in candidates:
        # Só vale quem escreveu depois do sorteio (horário da Meta tem precisão de segundos).
        if member.last_inbound_at < member.drawn_at.replace(microsecond=0):  # type: ignore[operator, union-attr]
            continue
        if not is_chat_open(member.last_inbound_at, now) or _request_blocked(db, member, now):
            continue
        log = _send_text_and_log(
            db, sender, member, MessageKind.CLUE_REQUEST, CLUE_REQUEST_TEXT.format(name=member.name)
        )
        if log.status == MessageStatus.SENT.value:
            member.clue_request_sent_at = now
            db.commit()


def process_clues(db: Session, sender: MessageSender, now: datetime | None = None) -> None:
    """Um ciclo do worker: pede pistas, confirma as recebidas e entrega as que já podem ir."""
    now = now or utcnow()
    _request_clues(db, sender, now)

    for clue in db.scalars(select(Clue).where(Clue.ack_sent_at.is_(None)).order_by(Clue.id)).all():
        giver = db.get(Member, clue.giver_id)
        if giver is not None and is_chat_open(giver.last_inbound_at, now):
            _send_text_and_log(db, sender, giver, MessageKind.CLUE_ACK, CLUE_ACK_TEXT)
        # Melhor esforço: a confirmação não é repetida se falhar.
        clue.ack_sent_at = now
        db.commit()

    writers = set(db.scalars(select(Clue.giver_id).distinct()))
    due = db.scalars(
        select(Clue)
        .where(Clue.sent_at.is_(None), Clue.send_after <= now, Clue.attempts < MAX_CLUE_ATTEMPTS)
        .order_by(Clue.id)
    ).all()
    for clue in due:
        # Só vai depois do atraso E de o amigo ter enviado a própria pista (o que ocorrer depois).
        if clue.receiver_id not in writers:
            continue
        receiver = db.get(Member, clue.receiver_id)
        # Janela fechada: a pista espera até o destinatário escrever de novo.
        if receiver is None or not is_chat_open(receiver.last_inbound_at, now):
            continue
        log = _send_text_and_log(
            db,
            sender,
            receiver,
            MessageKind.CLUE_DELIVERY,
            CLUE_DELIVERY_TEXT.format(text=clue.text),
        )
        if log.status == MessageStatus.SENT.value:
            clue.sent_at = now
        else:
            clue.attempts += 1
            clue.send_after = now + RETRY_DELAY
        db.commit()
