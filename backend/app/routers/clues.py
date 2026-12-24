from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.schemas import ClueIn, MyCluesOut
from app.security import clue_limiter
from app.services import web_clues

router = APIRouter(prefix="/clues", tags=["clues"])


def _out(db: Session, token: str) -> MyCluesOut:
    sent, received, can_receive = web_clues.my_clues(db, token)
    return MyCluesOut(sent=sent, received=received, can_receive=can_receive)


@router.get("/{token}")
def get_my_clues(token: str, db: Annotated[Session, Depends(get_db)]) -> MyCluesOut:
    return _out(db, token)


@router.post("/{token}", status_code=status.HTTP_201_CREATED)
def post_clue(
    token: str,
    body: ClueIn,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MyCluesOut:
    clue_limiter.check(token, 120)  # só contra abuso: 2 pistas por minuto, em média
    web_clues.write_clue(db, token, body.text, timedelta(seconds=settings.clue_delay_seconds))
    return _out(db, token)
