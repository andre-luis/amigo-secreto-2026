import hashlib
import hmac
import json
import logging
from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models import MessageLog, MessageStatus, utcnow
from app.services.inbound import handle_inbound_message

logger = logging.getLogger("amigo.webhook")
router = APIRouter(prefix="/webhooks", tags=["webhooks"])

# O webhook só avança o status; eventos atrasados não podem regredir "read" para "sent".
_RANK = {
    MessageStatus.QUEUED: 0,
    MessageStatus.SENT: 1,
    MessageStatus.DELIVERED: 2,
    MessageStatus.READ: 3,
}


@router.get("/whatsapp")
def verify(
    settings: Annotated[Settings, Depends(get_settings)],
    mode: Annotated[str | None, Query(alias="hub.mode")] = None,
    token: Annotated[str | None, Query(alias="hub.verify_token")] = None,
    challenge: Annotated[str | None, Query(alias="hub.challenge")] = None,
) -> Response:
    expected = settings.whatsapp_verify_token
    if (
        mode == "subscribe"
        and challenge is not None
        and token is not None
        and expected
        and hmac.compare_digest(token.encode(), expected.encode())
    ):
        return Response(content=challenge, media_type="text/plain")
    raise HTTPException(status_code=403)


def _signature_is_valid(body: bytes, header: str | None, app_secret: str) -> bool:
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    digest = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header.removeprefix("sha256="), digest)


def _apply_status(db: Session, status: dict[str, Any]) -> None:
    provider_id, new = status.get("id"), status.get("status")
    if not provider_id or new not in {s.value for s in MessageStatus}:
        return
    log = db.scalars(
        select(MessageLog).where(MessageLog.provider_message_id == provider_id)
    ).first()
    if log is None:
        return

    new_status = MessageStatus(new)
    if new_status is MessageStatus.FAILED:
        errors = status.get("errors") or [{}]
        log.status = MessageStatus.FAILED.value
        # Só código e título: o payload completo pode conter dados do destinatário.
        log.error = f"{errors[0].get('code')}: {errors[0].get('title')}"[:255]
    elif new_status in _RANK and _RANK[new_status] > _RANK.get(MessageStatus(log.status), 0):
        log.status = new_status.value
    log.updated_at = utcnow()


@router.post("/whatsapp")
async def receive(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    body = await request.body()
    if not _signature_is_valid(
        body, request.headers.get("X-Hub-Signature-256"), settings.whatsapp_app_secret
    ):
        raise HTTPException(status_code=403)

    try:
        payload = json.loads(body)
        values = [
            change.get("value", {})
            for entry in payload.get("entry", [])
            for change in entry.get("changes", [])
        ]
        statuses = [s for value in values for s in value.get("statuses", [])]
        messages = [m for value in values for m in value.get("messages", [])]
    except (ValueError, AttributeError, TypeError):
        # Assinatura válida mas formato inesperado: responde 200 para a Meta não reenviar.
        logger.warning("webhook com payload inesperado ignorado")
        return {"status": "ignored"}

    for status in statuses:
        if isinstance(status, dict):
            _apply_status(db, status)
    db.commit()
    delay = timedelta(seconds=settings.clue_delay_seconds)
    for message in messages:
        if not isinstance(message, dict):
            continue
        try:
            handle_inbound_message(db, message, delay)
            db.commit()
        except Exception as exc:
            # Uma mensagem problemática não pode fazer a Meta reenviar o lote inteiro.
            db.rollback()
            logger.error("falha ao registrar mensagem recebida: %s", exc.__class__.__name__)
    db.commit()
    return {"status": "ok"}
