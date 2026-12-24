from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def utcnow() -> datetime:
    """UTC sem tzinfo: MySQL DATETIME não guarda fuso."""
    return datetime.now(UTC).replace(tzinfo=None)


class MemberStatus(StrEnum):
    PRESENTED = "presented"
    CONFIRMED = "confirmed"
    DRAWED = "drawed"
    MSG_SENT = "msg_sent"
    MSG_ACCEPTED = "msg_accepted"


class MessageKind(StrEnum):
    JOIN_CONFIRMATION = "join_confirmation"
    DRAW_RESULT = "draw_result"
    FINAL = "final"
    CLUE_REQUEST = "clue_request"
    CLUE_ACK = "clue_ack"
    CLUE_DELIVERY = "clue_delivery"


class MessageStatus(StrEnum):
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"


def _in_list(column: str, enum: type[StrEnum]) -> str:
    values = ", ".join(f"'{e.value}'" for e in enum)
    return f"{column} IN ({values})"


class Member(Base):
    __tablename__ = "member"
    __table_args__ = (CheckConstraint(_in_list("status", MemberStatus), name="status_valid"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(80))
    # Somente dígitos (DDD + número, 11 dígitos); o +55 é adicionado no envio.
    phone: Mapped[str] = mapped_column(String(11), unique=True)
    gift_ideas: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(16), default=MemberStatus.PRESENTED.value)
    join_token: Mapped[str] = mapped_column(String(64), unique=True)
    draw_token: Mapped[str | None] = mapped_column(String(64), unique=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    drawn_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    msg_sent_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    msg_accepted_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    # Última mensagem recebida do membro no WhatsApp: abre a janela de 24h para texto livre.
    last_inbound_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    # Quando o app pediu a pista a este membro; só as mensagens depois disso viram pistas.
    clue_request_sent_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)


class Exclusion(Base):
    """`member_id` NÃO pode tirar `excluded_member_id` (direcional).

    Não há CHECK (member_id <> excluded_member_id): o MySQL proíbe CHECK em colunas
    usadas em FK com ON DELETE CASCADE. A regra é validada na camada de serviço.
    """

    __tablename__ = "exclusion"

    member_id: Mapped[int] = mapped_column(
        ForeignKey("member.id", ondelete="CASCADE"), primary_key=True
    )
    excluded_member_id: Mapped[int] = mapped_column(
        ForeignKey("member.id", ondelete="CASCADE"), primary_key=True
    )


class Assignment(Base):
    """Resultado do sorteio. A unicidade de giver e receiver garante uma permutação."""

    __tablename__ = "assignment"
    __table_args__ = (CheckConstraint("giver_id <> receiver_id", name="no_self_draw"),)

    giver_id: Mapped[int] = mapped_column(ForeignKey("member.id"), primary_key=True)
    receiver_id: Mapped[int] = mapped_column(ForeignKey("member.id"), unique=True)


class AppSettings(Base):
    """Linha única (id = 1), criada na migration."""

    __tablename__ = "app_settings"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    list_frozen: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    draw_done_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    final_message_sent_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)


class MessageLog(Base):
    __tablename__ = "message_log"
    __table_args__ = (
        CheckConstraint(_in_list("kind", MessageKind), name="kind_valid"),
        CheckConstraint(_in_list("status", MessageStatus), name="status_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("member.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(16), default=MessageStatus.QUEUED.value)
    provider_message_id: Mapped[str | None] = mapped_column(String(128), index=True, default=None)
    error: Mapped[str | None] = mapped_column(String(255), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Clue(Base):
    """Pista escrita por `giver` para o amigo que ele tirou (`receiver`)."""

    __tablename__ = "clue"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    giver_id: Mapped[int] = mapped_column(ForeignKey("member.id"))
    receiver_id: Mapped[int] = mapped_column(ForeignKey("member.id"))
    text: Mapped[str] = mapped_column(Text)
    # Id da mensagem na Meta: o webhook pode ser reenviado e não deve duplicar a pista.
    provider_message_id: Mapped[str] = mapped_column(String(128), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    send_after: Mapped[datetime] = mapped_column(DateTime)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    ack_sent_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
