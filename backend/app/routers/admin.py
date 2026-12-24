from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.errors import AppError
from app.models import utcnow
from app.phone import format_phone
from app.schemas import (
    AdminListOut,
    AdminMemberOut,
    AdminSettingsOut,
    ClueStatsOut,
    DrawOut,
    ExclusionsIn,
    ExclusionsOut,
    SendOut,
)
from app.security import require_admin
from app.senders.base import MessageSender
from app.senders.factory import get_message_sender
from app.services import members as service
from app.services import messaging
from app.services.chat import chat_open_until

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _settings_out(view: service.AdminView) -> AdminSettingsOut:
    settings, clues = view.settings, view.clues
    return AdminSettingsOut(
        list_frozen=settings.list_frozen,
        draw_done=settings.draw_done_at is not None,
        draw_done_at=settings.draw_done_at,
        final_message_sent_at=settings.final_message_sent_at,
        can_send_final=view.can_send_final and settings.final_message_sent_at is None,
        counts=view.counts,
        clues=ClueStatsOut(**vars(clues)),
    )


def _list(db: Session) -> AdminListOut:
    view = service.admin_view(db)
    # Nunca expõe o resultado do sorteio: só status, exclusões e falhas de envio.
    return AdminListOut(
        settings=_settings_out(view),
        members=[
            AdminMemberOut(
                id=m.id,
                name=m.name,
                phone_formatted=format_phone(m.phone),
                gift_ideas=m.gift_ideas,
                status=m.status,
                excluded_ids=view.excluded.get(m.id, []),
                created_at=m.created_at,
                failed_last_message=m.id in view.failed_last,
                chat_open=view.chat_open[m.id],
                chat_open_until=chat_open_until(m.last_inbound_at),
            )
            for m in view.members
        ],
    )


@router.get("/members")
def list_members(db: Annotated[Session, Depends(get_db)]) -> AdminListOut:
    return _list(db)


@router.delete("/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_member(member_id: int, db: Annotated[Session, Depends(get_db)]) -> Response:
    service.delete_member(db, member_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/members/{member_id}/exclusions")
def put_exclusions(
    member_id: int, body: ExclusionsIn, db: Annotated[Session, Depends(get_db)]
) -> ExclusionsOut:
    return ExclusionsOut(excluded_ids=service.set_exclusions(db, member_id, body.excluded_ids))


@router.post("/list/freeze")
def freeze(db: Annotated[Session, Depends(get_db)]) -> AdminListOut:
    service.set_frozen(db, True)
    return _list(db)


@router.post("/list/unfreeze")
def unfreeze(db: Annotated[Session, Depends(get_db)]) -> AdminListOut:
    service.set_frozen(db, False)
    return _list(db)


@router.post("/draw")
def run_draw(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DrawOut:
    return DrawOut(drawn_count=service.run_draw(db, settings.draw_max_attempts))


@router.post("/messages/draw")
def send_draw_messages(
    db: Annotated[Session, Depends(get_db)],
    sender: Annotated[MessageSender, Depends(get_message_sender)],
) -> SendOut:
    if service.get_settings_row(db).draw_done_at is None:
        raise AppError(409, "DRAW_NOT_DONE", "O sorteio ainda não foi realizado.")
    sent, failed = messaging.send_draw_messages(db, sender)
    return SendOut(sent=sent, failed=failed)


@router.post("/messages/final")
def send_final(
    db: Annotated[Session, Depends(get_db)],
    sender: Annotated[MessageSender, Depends(get_message_sender)],
) -> SendOut:
    view = service.admin_view(db)
    if view.settings.final_message_sent_at is not None:
        raise AppError(409, "FINAL_ALREADY_SENT", "A confirmação final já foi enviada.")
    if not view.can_send_final:
        raise AppError(409, "NOT_ALL_ACCEPTED", "Nem todos os membros confirmaram ainda.")

    sent, failed = messaging.send_final_messages(db, sender)
    if failed == 0:
        row = service.get_settings_row(db, lock=True)
        row.final_message_sent_at = utcnow()
        db.commit()
    return SendOut(sent=sent, failed=failed)
