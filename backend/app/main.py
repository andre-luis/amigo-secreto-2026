import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.errors import register_error_handlers
from app.routers import admin, confirmations, public, webhooks
from app.senders.factory import get_message_sender

settings = get_settings()
logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("amigo")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    get_message_sender()  # falha na subida, e não no primeiro envio, se a config estiver incompleta
    logger.info("MESSAGE_SENDER=%s", settings.message_sender)
    yield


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
api.include_router(admin.router)
api.include_router(webhooks.router)
app.include_router(api)
