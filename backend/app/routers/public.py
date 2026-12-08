from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import AppError
from app.phone import format_phone, normalize_phone
from app.schemas import MemberCreate, PublicStatus, SignupOut
from app.security import limit_signup
from app.senders.base import MessageSender
from app.senders.factory import get_message_sender
from app.services import members as service
from app.services.messaging import send_join_confirmation

router = APIRouter(tags=["public"])


@router.get("/public/status")
def public_status(db: Annotated[Session, Depends(get_db)]) -> PublicStatus:
    row = service.get_settings_row(db)
    return PublicStatus(list_frozen=row.list_frozen, draw_done=row.draw_done_at is not None)


@router.post("/members", status_code=status.HTTP_201_CREATED, dependencies=[Depends(limit_signup)])
def signup(
    body: MemberCreate,
    db: Annotated[Session, Depends(get_db)],
    sender: Annotated[MessageSender, Depends(get_message_sender)],
) -> SignupOut:
    phone = normalize_phone(body.phone)
    member = service.register_member(db, body.name, phone, body.gift_ideas)
    if not send_join_confirmation(db, sender, member):
        # O cadastro é mantido: reenviar o formulário com o mesmo número tenta de novo.
        raise AppError(
            502,
            "MESSAGE_SEND_FAILED",
            "Não conseguimos enviar a mensagem agora. Tente novamente em instantes.",
        )
    return SignupOut(phone_masked=format_phone(phone))
