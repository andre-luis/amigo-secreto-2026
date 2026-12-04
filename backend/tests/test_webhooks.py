import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.main import app
from app.models import Member, MessageLog

APP_SECRET = "segredo-do-app-de-teste"
VERIFY_TOKEN = "token-de-verificacao-de-teste"
URL = "/api/webhooks/whatsapp"


@pytest.fixture(autouse=True)
def whatsapp_settings():  # type: ignore[no-untyped-def]
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="sqlite://",
        admin_secret="x" * 24,
        whatsapp_app_secret=APP_SECRET,
        whatsapp_verify_token=VERIFY_TOKEN,
    )
    yield
    app.dependency_overrides.pop(get_settings, None)


def sign(body: bytes, secret: str = APP_SECRET) -> dict[str, str]:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return {"X-Hub-Signature-256": f"sha256={digest}", "Content-Type": "application/json"}


def payload(wamid: str, status: str, **extra: object) -> bytes:
    item = {"id": wamid, "status": status, **extra}
    return json.dumps(
        {"entry": [{"changes": [{"field": "messages", "value": {"statuses": [item]}}]}]}
    ).encode()


def make_log(db: Session, wamid: str, status: str = "sent") -> MessageLog:
    member = Member(name="A", phone="11912345678", gift_ideas="x", join_token="t")
    db.add(member)
    db.commit()
    log = MessageLog(
        member_id=member.id, kind="join_confirmation", status=status, provider_message_id=wamid
    )
    db.add(log)
    db.commit()
    return log


def test_verification_returns_challenge(client: TestClient) -> None:
    response = client.get(
        URL,
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": VERIFY_TOKEN,
            "hub.challenge": "12345",
        },
    )
    assert response.status_code == 200
    assert response.text == "12345"


@pytest.mark.parametrize("token", ["errado", ""])
def test_verification_rejects_wrong_token(client: TestClient, token: str) -> None:
    response = client.get(
        URL, params={"hub.mode": "subscribe", "hub.verify_token": token, "hub.challenge": "1"}
    )
    assert response.status_code == 403


def test_post_rejects_missing_or_bad_signature(client: TestClient) -> None:
    body = payload("wamid.1", "delivered")
    assert client.post(URL, content=body).status_code == 403
    assert client.post(URL, content=body, headers=sign(body, "outro-segredo")).status_code == 403


def test_post_rejects_everything_when_app_secret_is_not_configured(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="sqlite://", admin_secret="x" * 24
    )
    body = payload("wamid.1", "delivered")
    assert client.post(URL, content=body, headers=sign(body, "")).status_code == 403


def test_status_advances_but_never_regresses(client: TestClient, db: Session) -> None:
    log = make_log(db, "wamid.1")

    for status, expected in [("delivered", "delivered"), ("read", "read"), ("delivered", "read")]:
        body = payload("wamid.1", status)
        assert client.post(URL, content=body, headers=sign(body)).status_code == 200
        db.refresh(log)
        assert log.status == expected


def test_failed_status_records_error_code_and_title_only(client: TestClient, db: Session) -> None:
    log = make_log(db, "wamid.2")
    body = payload(
        "wamid.2",
        "failed",
        errors=[{"code": 131026, "title": "Message undeliverable", "error_data": {"details": "x"}}],
    )
    assert client.post(URL, content=body, headers=sign(body)).status_code == 200
    db.refresh(log)
    assert log.status == "failed"
    assert log.error == "131026: Message undeliverable"


def test_unknown_message_and_malformed_payload_return_200(client: TestClient, db: Session) -> None:
    body = payload("wamid.desconhecido", "read")
    assert client.post(URL, content=body, headers=sign(body)).status_code == 200
    bad = b'{"entry": 5}'
    assert client.post(URL, content=bad, headers=sign(bad)).status_code == 200
