import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Assignment, Clue, Member, utcnow

logger = logging.getLogger("amigo.inbound")

MAX_CLUE_CHARS = 2000


def match_member(db: Session, wa_id: str) -> Member | None:
    """Casa o número do WhatsApp (55 + DDD + número) com um membro.

    Alguns DDDs chegam sem o 9º dígito; nesse caso tenta também a versão com o 9.
    """
    national = wa_id.removeprefix("55")
    candidates = {national}
    if len(national) == 10:
        candidates.add(f"{national[:2]}9{national[2:]}")
    return db.scalars(select(Member).where(Member.phone.in_(candidates))).first()


def _message_time(message: dict[str, Any], now: datetime) -> datetime:
    try:
        sent = datetime.fromtimestamp(int(message["timestamp"]), UTC).replace(tzinfo=None)
    except (KeyError, ValueError, TypeError, OverflowError):
        return now
    return min(sent, now)  # relógios diferentes não podem colocar a mensagem no futuro


def handle_inbound_message(db: Session, message: dict[str, Any], delay: timedelta) -> None:
    """Registra uma mensagem recebida: abre a janela de chat e, depois do pedido, grava a pista."""
    wa_id, message_id, kind = message.get("from"), message.get("id"), message.get("type")
    if not isinstance(wa_id, str) or not isinstance(message_id, str):
        return
    member = match_member(db, wa_id)
    if member is None:
        return

    now = utcnow()
    sent_at = _message_time(message, now)
    # Reações não abrem a janela de atendimento.
    if kind != "reaction" and (member.last_inbound_at is None or sent_at > member.last_inbound_at):
        member.last_inbound_at = sent_at

    if kind != "text":
        return
    # O horário da Meta tem precisão de segundos: compara sem as frações do pedido.
    # Mensagens anteriores ao pedido (o "oi") não são pistas.
    requested = member.clue_request_sent_at
    if requested is None or sent_at < requested.replace(microsecond=0):
        return
    assignment = db.get(Assignment, member.id)
    body = message.get("text", {}).get("body") if isinstance(message.get("text"), dict) else None
    if assignment is None or not isinstance(body, str) or not body.strip():
        return
    if db.scalars(select(Clue.id).where(Clue.provider_message_id == message_id)).first():
        return  # reenvio do webhook

    db.add(
        Clue(
            giver_id=member.id,
            receiver_id=assignment.receiver_id,
            text=body.strip()[:MAX_CLUE_CHARS],
            provider_message_id=message_id,
            send_after=now + delay,
        )
    )
    # Sem o texto nem o par no log: só o fato de que uma pista chegou.
    logger.info("pista registrada")
