import re
import threading

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import (
    Assignment,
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

# Evita dois envios em massa simultâneos (o backend roda com um único processo).
_batch_lock = threading.Lock()

_SUCCESS = (MessageStatus.SENT.value, MessageStatus.DELIVERED.value, MessageStatus.READ.value)


def sanitize_param(text: str) -> str:
    """Parâmetros de template não aceitam quebras de linha, tabs nem espaços repetidos."""
    return re.sub(r"\s+", " ", text).strip()


def _send_and_log(
    db: Session,
    sender: MessageSender,
    member: Member,
    kind: MessageKind,
    template: str,
    params: list[str],
    button_token: str | None = None,
) -> MessageLog:
    log = MessageLog(member_id=member.id, kind=kind.value, status=MessageStatus.QUEUED.value)
    db.add(log)
    db.flush()
    try:
        result = sender.send_template(
            member.phone, template, [sanitize_param(p) for p in params], button_token
        )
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
