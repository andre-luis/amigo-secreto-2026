from datetime import UTC, datetime
from typing import Annotated

from pydantic import BaseModel, PlainSerializer, StringConstraints, field_validator

# O banco guarda UTC sem fuso; na API a data sai com "Z" para o navegador não assumir horário local.
UtcDatetime = Annotated[
    datetime, PlainSerializer(lambda d: d.replace(tzinfo=UTC).isoformat().replace("+00:00", "Z"))
]

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
GiftIdeas = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class MemberCreate(BaseModel):
    name: Name
    phone: Annotated[str, StringConstraints(max_length=40)]
    gift_ideas: GiftIdeas

    @field_validator("name")
    @classmethod
    def _single_line_name(cls, value: str) -> str:
        return " ".join(value.split())


class SignupOut(BaseModel):
    phone_masked: str


class PublicStatus(BaseModel):
    list_frozen: bool
    draw_done: bool


class JoinConfirmationOut(BaseModel):
    name: str
    phone_formatted: str
    gift_ideas: str
    status: str


class DrawConfirmationOut(BaseModel):
    name: str
    status: str


class ClueStatsOut(BaseModel):
    asked: int
    writers: int
    received: int
    delivered: int
    pending: int


class AdminSettingsOut(BaseModel):
    list_frozen: bool
    draw_done: bool
    draw_done_at: UtcDatetime | None
    final_message_sent_at: UtcDatetime | None
    can_send_final: bool
    counts: dict[str, int]
    clues: ClueStatsOut


class AdminMemberOut(BaseModel):
    id: int
    name: str
    phone_formatted: str
    gift_ideas: str
    status: str
    excluded_ids: list[int]
    created_at: UtcDatetime
    failed_last_message: bool
    chat_open: bool
    chat_open_until: UtcDatetime | None


class AdminListOut(BaseModel):
    settings: AdminSettingsOut
    members: list[AdminMemberOut]


class ExclusionsIn(BaseModel):
    excluded_ids: list[int]


class ExclusionsOut(BaseModel):
    excluded_ids: list[int]


class DrawOut(BaseModel):
    drawn_count: int


class SendOut(BaseModel):
    sent: int
    failed: int = 0


class ClueIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class MyCluesOut(BaseModel):
    """Só o que o próprio membro pode ver: as pistas que escreveu e as que recebeu."""

    sent: list[str]
    received: list[str]
    can_receive: bool
