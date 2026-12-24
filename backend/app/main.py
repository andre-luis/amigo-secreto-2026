import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal, get_db
from app.errors import register_error_handlers
from app.routers import admin, clues, confirmations, public, webhooks
from app.senders.factory import get_message_sender
from app.services.messaging import process_clues

settings = get_settings()
logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("amigo")


def _clue_worker(stop: threading.Event) -> None:
    """Entrega as pistas vencidas. O atraso fica no banco, então um reinício não perde nada."""
    sender = get_message_sender()
    while not stop.wait(settings.clue_worker_interval_seconds):
        try:
            with SessionLocal() as db:
                process_clues(db, sender)
        except Exception as exc:  # o worker nunca pode morrer por uma falha pontual
            logger.error("worker de pistas: %s", exc.__class__.__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    get_message_sender()  # falha na subida, e não no primeiro envio, se a config estiver incompleta
    logger.info("MESSAGE_SENDER=%s", settings.message_sender)
    stop = threading.Event()
    worker = None
    if settings.clue_worker_enabled:
        worker = threading.Thread(target=_clue_worker, args=(stop,), daemon=True)
        worker.start()
    yield
    stop.set()
    if worker:
        worker.join(timeout=5)


app = FastAPI(
    title="Amigo Secreto",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)
register_error_handlers(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_methods=["*"],
    allow_headers=["*"],
)

api = APIRouter(prefix="/api")


@api.get("/health")
def health(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.error("healthcheck: banco indisponível: %s", exc.__class__.__name__)
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    return {"status": "ok"}


api.include_router(public.router)
api.include_router(confirmations.router)
api.include_router(clues.router)
api.include_router(admin.router)
api.include_router(webhooks.router)
app.include_router(api)
