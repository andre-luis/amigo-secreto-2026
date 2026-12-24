import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Assignment, Clue, Member, utcnow
from app.services.members import by_token


def _drawn_member(db: Session, token: str) -> Member:
    member = by_token(db, Member.draw_token, token)
    if member.drawn_at is None:
        raise AppError(404, "TOKEN_INVALID", "Link inválido ou expirado.")
    return member


def write_clue(db: Session, token: str, text: str, delay: timedelta) -> None:
    """Grava uma pista escrita pelo site. Não há limite de pistas por pessoa."""
    member = _drawn_member(db, token)
    assignment = db.get(Assignment, member.id)
    if assignment is None:
        raise AppError(404, "TOKEN_INVALID", "Link inválido ou expirado.")
    now = utcnow()
    db.add(
        Clue(
            giver_id=member.id,
            receiver_id=assignment.receiver_id,
            text=text,
            provider_message_id=f"web:{uuid.uuid4().hex}",
            send_after=now + delay,
            ack_sent_at=now,  # no site o autor já vê a confirmação na tela
        )
    )
    db.commit()


def my_clues(db: Session, token: str) -> tuple[list[str], list[str], bool]:
    """(enviadas, recebidas visíveis, pode_receber).

    Uma pista só aparece para o destinatário depois do atraso e de ele ter escrito a própria.
    """
    member = _drawn_member(db, token)
    sent = list(
        db.scalars(select(Clue.text).where(Clue.giver_id == member.id).order_by(Clue.id)).all()
    )
    if not sent:
        return [], [], False
    received = db.scalars(
        select(Clue.text)
        .where(Clue.receiver_id == member.id, Clue.send_after <= utcnow())
        .order_by(Clue.id)
    ).all()
    return sent, list(received), True
