import os

# Define o ambiente ANTES de importar a aplicação: os testes nunca usam o banco do .env.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["ADMIN_SECRET"] = "segredo-de-teste-com-mais-de-24-caracteres"
os.environ["MESSAGE_SENDER"] = "console"

from collections.abc import Iterator  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import AppSettings  # noqa: E402
from app.security import clue_limiter, signup_limiter  # noqa: E402
from app.senders.base import SendResult  # noqa: E402
from app.senders.factory import get_message_sender  # noqa: E402

ADMIN_HEADERS = {"X-Admin-Secret": os.environ["ADMIN_SECRET"]}


@pytest.fixture
def db() -> Iterator[Session]:
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        session.add(AppSettings(id=1))
        session.commit()
        yield session
    Base.metadata.drop_all(engine)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@dataclass
class SentMessage:
    phone: str
    template: str
    params: list[str]
    button_token: str | None


@dataclass
class SentText:
    phone: str
    body: str


@dataclass
class FakeSender:
    sent: list[SentMessage] = field(default_factory=list)
    texts: list[SentText] = field(default_factory=list)
    fail_for: set[str] = field(default_factory=set)

    def send_text(self, to_phone: str, body: str) -> SendResult:
        if to_phone in self.fail_for:
            return SendResult(ok=False, error="falha simulada")
        self.texts.append(SentText(to_phone, body))
        return SendResult(ok=True, provider_message_id=f"wamid.text{len(self.texts)}")

    def texts_to(self, phone: str) -> list[str]:
        return [t.body for t in self.texts if t.phone == phone]

    def send_template(
        self,
        to_phone: str,
        template: str,
        params: list[str],
        button_token: str | None = None,
    ) -> SendResult:
        if to_phone in self.fail_for:
            return SendResult(ok=False, error="falha simulada")
        self.sent.append(SentMessage(to_phone, template, params, button_token))
        return SendResult(ok=True, provider_message_id=f"wamid.{len(self.sent)}")

    def to(self, phone: str, template: str) -> list[SentMessage]:
        return [m for m in self.sent if m.phone == phone and m.template == template]


@pytest.fixture
def sender() -> Iterator[FakeSender]:
    fake = FakeSender()
    app.dependency_overrides[get_message_sender] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_message_sender, None)


@pytest.fixture
def api(db: Session, sender: FakeSender) -> Iterator[TestClient]:
    """Cliente com tabelas criadas, linha de app_settings e sender falso."""
    signup_limiter.reset()
    clue_limiter.reset()
    yield TestClient(app)
    signup_limiter.reset()
    clue_limiter.reset()
