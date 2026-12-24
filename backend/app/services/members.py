from collections import Counter
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import (
    AppSettings,
    Assignment,
    Clue,
    Exclusion,
    Member,
    MemberStatus,
    MessageLog,
    MessageStatus,
    utcnow,
)
from app.security import new_token
from app.services.chat import is_chat_open
from app.services.draw import DrawNotFound, draw


def get_settings_row(db: Session, lock: bool = False) -> AppSettings:
    statement = select(AppSettings).where(AppSettings.id == 1)
    if lock:
        statement = statement.with_for_update()
    return db.execute(statement).scalar_one()


def _draw_done() -> AppError:
    return AppError(409, "DRAW_ALREADY_DONE", "O sorteio já foi realizado.")


# ---------- cadastro e confirmações ----------


def register_member(db: Session, name: str, phone: str, gift_ideas: str) -> Member:
    """Cria o membro, ou atualiza um `presented` com o mesmo número (reenvio)."""
    if get_settings_row(db).list_frozen:
        raise AppError(409, "LIST_FROZEN", "As inscrições estão encerradas.")

    member = db.scalars(select(Member).where(Member.phone == phone)).first()
    if member is None:
        member = Member(name=name, phone=phone, gift_ideas=gift_ideas, join_token=new_token())
        db.add(member)
    elif member.status == MemberStatus.PRESENTED.value:
        member.name = name
        member.gift_ideas = gift_ideas
        member.join_token = new_token()
    else:
        raise AppError(409, "PHONE_ALREADY_REGISTERED", "Este número já está cadastrado.")
    db.commit()
    return member


def _clean_token(token: str) -> str:
    # Paliativo: o botão dos templates na Meta foi salvo com um "{{1}}" literal na URL, então
    # os links chegam como ".../{{1}}<token>". Remover quando os templates forem corrigidos.
    return token.removeprefix("{{1}}")


def _by_token(db: Session, column: object, token: str) -> Member:
    member = db.scalars(
        select(Member).where(column == _clean_token(token))  # type: ignore[arg-type]
    ).first()
    if member is None:
        raise AppError(404, "TOKEN_INVALID", "Link inválido ou expirado.")
    return member


def confirm_join(db: Session, token: str) -> Member:
    member = _by_token(db, Member.join_token, token)
    if member.status == MemberStatus.PRESENTED.value:
        if get_settings_row(db).draw_done_at is not None:
            raise _draw_done()
        member.status = MemberStatus.CONFIRMED.value
        member.confirmed_at = utcnow()
        db.commit()
    return member


def confirm_draw(db: Session, token: str) -> Member:
    member = _by_token(db, Member.draw_token, token)
    if member.status in (MemberStatus.DRAWED.value, MemberStatus.MSG_SENT.value):
        # `drawed` aqui significa que a mensagem chegou mas o status não foi atualizado.
        member.status = MemberStatus.MSG_ACCEPTED.value
        member.msg_sent_at = member.msg_sent_at or utcnow()
        member.msg_accepted_at = utcnow()
        db.commit()
    return member


# ---------- administração ----------


def delete_member(db: Session, member_id: int) -> None:
    if get_settings_row(db).draw_done_at is not None:
        raise _draw_done()
    member = db.get(Member, member_id)
    if member is None:
        raise AppError(404, "MEMBER_NOT_FOUND", "Membro não encontrado.")
    db.delete(member)
    db.commit()


def set_exclusions(db: Session, member_id: int, excluded_ids: list[int]) -> list[int]:
    if get_settings_row(db).draw_done_at is not None:
        raise _draw_done()
    if db.get(Member, member_id) is None:
        raise AppError(404, "MEMBER_NOT_FOUND", "Membro não encontrado.")
    wanted = set(excluded_ids)
    if member_id in wanted:
        raise AppError(422, "VALIDATION_ERROR", "Ninguém pode ser excluído de si mesmo.")
    existing = set(db.scalars(select(Member.id).where(Member.id.in_(wanted))))
    if existing != wanted:
        raise AppError(422, "VALIDATION_ERROR", "Há membros inexistentes na lista.")

    db.execute(delete(Exclusion).where(Exclusion.member_id == member_id))
    db.add_all(Exclusion(member_id=member_id, excluded_member_id=i) for i in sorted(wanted))
    db.commit()
    return sorted(wanted)


def set_frozen(db: Session, frozen: bool) -> AppSettings:
    row = get_settings_row(db, lock=True)
    if not frozen and row.draw_done_at is not None:
        raise _draw_done()
    row.list_frozen = frozen
    db.commit()
    return row


def run_draw(db: Session, max_attempts: int) -> int:
    """Sorteia entre os `confirmed`, de forma atômica. Devolve quantos foram sorteados."""
    row = get_settings_row(db, lock=True)
    if row.draw_done_at is not None:
        raise _draw_done()

    members = db.scalars(
        select(Member).where(Member.status == MemberStatus.CONFIRMED.value).order_by(Member.id)
    ).all()
    if len(members) < 2:
        raise AppError(422, "NOT_ENOUGH_MEMBERS", "São necessários ao menos 2 membros confirmados.")

    ids = [m.id for m in members]
    forbidden: dict[int, set[int]] = {i: set() for i in ids}
    for exclusion in db.scalars(select(Exclusion)):
        # Exclusões que apontam para quem não é `confirmed` são ignoradas.
        if exclusion.member_id in forbidden and exclusion.excluded_member_id in forbidden:
            forbidden[exclusion.member_id].add(exclusion.excluded_member_id)

    try:
        pairs = draw(ids, forbidden, max_attempts)
    except DrawNotFound:
        db.rollback()
        raise AppError(
            422,
            "DRAW_NOT_FOUND",
            "Não foi possível sortear com as exclusões atuais. "
            "Revise as exclusões e tente novamente.",
        ) from None

    now = utcnow()
    db.add_all(Assignment(giver_id=g, receiver_id=r) for g, r in pairs.items())
    for member in members:
        member.status = MemberStatus.DRAWED.value
        member.drawn_at = now
        member.draw_token = new_token()
    row.list_frozen = True
    row.draw_done_at = now
    db.commit()
    return len(members)


# ---------- consulta do painel ----------


@dataclass
class ClueStats:
    asked: int
    writers: int
    received: int
    delivered: int
    pending: int


@dataclass
class AdminView:
    settings: AppSettings
    members: list[Member]
    excluded: dict[int, list[int]]
    failed_last: set[int]
    counts: dict[str, int]
    can_send_final: bool
    chat_open: dict[int, bool]
    clues: ClueStats


def admin_view(db: Session) -> AdminView:
    settings = get_settings_row(db)
    members = list(db.scalars(select(Member).order_by(Member.created_at, Member.id)))

    excluded: dict[int, list[int]] = {}
    for exclusion in db.scalars(select(Exclusion).order_by(Exclusion.excluded_member_id)):
        excluded.setdefault(exclusion.member_id, []).append(exclusion.excluded_member_id)

    last_status: dict[int, str] = {}
    for member_id, status in db.execute(
        select(MessageLog.member_id, MessageLog.status).order_by(MessageLog.id)
    ):
        last_status[member_id] = status
    failed_last = {i for i, s in last_status.items() if s == MessageStatus.FAILED.value}

    counts = Counter(m.status for m in members)
    drawn = [m for m in members if m.drawn_at is not None]
    can_send_final = (
        settings.draw_done_at is not None
        and bool(drawn)
        and all(m.status == MemberStatus.MSG_ACCEPTED.value for m in drawn)
    )

    now = utcnow()
    chat_open = {m.id: is_chat_open(m.last_inbound_at, now) for m in members}
    clues = _clue_stats(db, drawn)
    return AdminView(
        settings=settings,
        members=members,
        excluded=excluded,
        failed_last=failed_last,
        counts={s.value: counts.get(s.value, 0) for s in MemberStatus},
        can_send_final=can_send_final,
        chat_open=chat_open,
        clues=clues,
    )


def _clue_stats(db: Session, drawn: list[Member]) -> ClueStats:
    def count(*conditions: object) -> int:
        statement = select(func.count(Clue.id)).where(*conditions)  # type: ignore[arg-type]
        return db.scalar(statement) or 0

    return ClueStats(
        asked=len([m for m in drawn if m.clue_request_sent_at is not None]),
        writers=db.scalar(select(func.count(func.distinct(Clue.giver_id)))) or 0,
        received=count(),
        delivered=count(Clue.sent_at.is_not(None)),
        pending=count(Clue.sent_at.is_(None)),
    )
