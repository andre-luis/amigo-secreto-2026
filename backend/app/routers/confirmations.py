from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.phone import format_phone
from app.schemas import DrawConfirmationOut, JoinConfirmationOut
from app.services import members as service

# POST (e não GET): o WhatsApp pré-visualiza links com GET e confirmaria sozinho.
router = APIRouter(prefix="/confirmations", tags=["confirmations"])


@router.post("/join/{token}")
def confirm_join(token: str, db: Annotated[Session, Depends(get_db)]) -> JoinConfirmationOut:
    member = service.confirm_join(db, token)
    return JoinConfirmationOut(
        name=member.name,
        phone_formatted=format_phone(member.phone),
        gift_ideas=member.gift_ideas,
        status=member.status,
    )


@router.post("/draw/{token}")
def confirm_draw(token: str, db: Annotated[Session, Depends(get_db)]) -> DrawConfirmationOut:
    member = service.confirm_draw(db, token)
    return DrawConfirmationOut(name=member.name, status=member.status)
