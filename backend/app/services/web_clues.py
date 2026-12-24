import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Assignment, Clue, Member, utcnow
from app.services.members import by_token

MAX_CLUES_PER_MEMBER = 20


def _drawn_member(db: Session, token: str) -> Member:
    member = by_token(db, Member.draw_token, token)
    if member.drawn_at is None:
        raise AppError(404, "TOKEN_INVALID", "Link inválido ou expirado.")
    return member


def write_clue(db: Session, token: str, text: str, delay: timedelta) -> int:
    """Grava uma pista escrita pelo site. Devolve quantas pistas o membro já escreveu."""
    member = _drawn_member(db, token)
    assignment = db.get(Assignment, member.id)
    if assignment is None:
        raise AppError(404, "TOKEN_INVALID", "Link inválido ou expirado.")
    written = db.scalar(select(func.count(Clue.id)).where(Clue.giver_id == member.id)) or 0
    if written >= MAX_CLUES_PER_MEMBER:
        raise AppError(409, "CLUE_LIMIT", "Você já enviou o máximo de pistas permitido.")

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
    return written + 1


def my_clues(db: Session, token: str) -> tuple[int, list[str], bool]:
    """(escritas, recebidas visíveis, pode_receber).

    Uma pista só aparece para o destinatário depois do atraso e de ele ter escrito a própria.
    """
    member = _drawn_member(db, token)
    written = db.scalar(select(func.count(Clue.id)).where(Clue.giver_id == member.id)) or 0
    if written == 0:
        return 0, [], False
    received = db.scalars(
        select(Clue.text)
        .where(Clue.receiver_id == member.id, Clue.send_after <= utcnow())
        .order_by(Clue.id)
    ).all()
    return written, list(received), True
