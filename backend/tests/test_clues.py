import hashlib
import hmac
import json
import time
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.main import app
from app.models import Assignment, Clue, Member, MessageLog, utcnow
from app.services.messaging import process_clues
from tests.conftest import ADMIN_HEADERS, FakeSender
from tests.test_api_flow import PHONES, admin, do_draw, setup_confirmed

APP_SECRET = "segredo-do-app-de-teste"
WEBHOOK = "/api/webhooks/whatsapp"


@pytest.fixture(autouse=True)
def webhook_settings() -> Iterator[None]:
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="sqlite://",
        admin_secret=ADMIN_HEADERS["X-Admin-Secret"],
        whatsapp_app_secret=APP_SECRET,
    )
    yield
    app.dependency_overrides.pop(get_settings, None)


def inbound(
    api: TestClient,
    phone: str,
    text: str = "oi",
    *,
    msg_id: str | None = None,
    ts: int | None = None,
    kind: str = "text",
    wa_id: str | None = None,
) -> None:
    message: dict[str, Any] = {
        "from": wa_id or f"55{phone}",
        "id": msg_id or f"wamid.in.{time.monotonic_ns()}",
        "timestamp": str(ts or int(time.time())),
        "type": kind,
    }
    if kind == "text":
        message["text"] = {"body": text}
    body = json.dumps(
        {"entry": [{"changes": [{"field": "messages", "value": {"messages": [message]}}]}]}
    ).encode()
    digest = hmac.new(APP_SECRET.encode(), body, hashlib.sha256).hexdigest()
    response = api.post(
        WEBHOOK,
        content=body,
        headers={"X-Hub-Signature-256": f"sha256={digest}", "Content-Type": "application/json"},
    )
    assert response.status_code == 200


def drawn_family(api: TestClient, sender: FakeSender, n: int = 3) -> None:
    setup_confirmed(api, sender, n)
    assert do_draw(api).status_code == 200


def tick(db: Session, sender: FakeSender, now: datetime | None = None) -> None:
    db.expire_all()  # o worker real abre uma sessão nova a cada ciclo
    process_clues(db, sender, now)


def say_hi(api: TestClient, db: Session, sender: FakeSender, phone: str) -> None:
    """O membro manda "oi" e o app responde pedindo a pista."""
    inbound(api, phone)
    tick(db, sender)


def receiver_phone(db: Session, giver_phone: str) -> str:
    giver = db.scalars(select(Member).where(Member.phone == giver_phone)).one()
    assignment = db.get(Assignment, giver.id)
    assert assignment is not None
    receiver = db.get(Member, assignment.receiver_id)
    assert receiver is not None
    return receiver.phone


def after_delay() -> datetime:
    return utcnow() + timedelta(seconds=601)


def deliveries(sender: FakeSender, phone: str) -> list[str]:
    return [t for t in sender.texts_to(phone) if t.startswith("Seu amigo secreto escreveu")]


# ---------- chat aberto ----------


def test_inbound_message_opens_the_chat_in_the_panel(api: TestClient, sender: FakeSender) -> None:
    setup_confirmed(api, sender, 2)
    assert [m["chat_open"] for m in admin(api)["members"]] == [False, False]

    inbound(api, PHONES[0])
    inbound(api, "11999999999")  # número desconhecido: ignorado

    members = admin(api)["members"]
    assert [m["chat_open"] for m in members] == [True, False]
    assert members[0]["chat_open_until"].endswith("Z")


def test_number_without_ninth_digit_matches_the_member(api: TestClient, sender: FakeSender) -> None:
    setup_confirmed(api, sender, 1)
    inbound(api, PHONES[0], wa_id="551111111111")  # 55 + DDD + 8 dígitos
    assert admin(api)["members"][0]["chat_open"] is True


def test_old_message_does_not_keep_the_window_open(api: TestClient, sender: FakeSender) -> None:
    setup_confirmed(api, sender, 1)
    inbound(api, PHONES[0], ts=int(time.time()) - 25 * 3600)
    assert admin(api)["members"][0]["chat_open"] is False


def test_reaction_does_not_open_the_window(api: TestClient, sender: FakeSender) -> None:
    setup_confirmed(api, sender, 1)
    inbound(api, PHONES[0], kind="reaction")
    assert admin(api)["members"][0]["chat_open"] is False


# ---------- o app pede a pista ao receber o "oi" ----------


def test_app_asks_for_a_clue_as_soon_as_a_drawn_member_says_hi(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    drawn_family(api, sender)
    say_hi(api, db, sender, PHONES[0])

    assert len(sender.texts_to(PHONES[0])) == 1
    assert "Mande uma pista para o seu amigo secreto" in sender.texts_to(PHONES[0])[0]
    assert "Pessoa 0" in sender.texts_to(PHONES[0])[0]
    # não espera os outros: ninguém mais foi acionado
    assert sender.texts_to(PHONES[1]) == [] and sender.texts_to(PHONES[2]) == []
    assert admin(api)["settings"]["clues"]["asked"] == 1

    tick(db, sender)  # não pede de novo
    assert len(sender.texts_to(PHONES[0])) == 1


def test_hi_before_the_draw_or_from_a_non_drawn_member_does_not_trigger_the_request(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    setup_confirmed(api, sender, 2)
    inbound(api, PHONES[0], ts=int(time.time()) - 3600)  # antes do sorteio
    do_draw(api)
    tick(db, sender)
    assert sender.texts == []

    api.post("/api/members", json={"name": "Tarde", "phone": PHONES[2], "gift_ideas": "x"})
    inbound(api, PHONES[2])  # nunca foi sorteado
    tick(db, sender)
    assert sender.texts == []


def test_failed_request_is_retried_with_a_pause(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    drawn_family(api, sender)
    sender.fail_for.add(PHONES[0])
    inbound(api, PHONES[0])
    tick(db, sender)
    tick(db, sender)  # logo em seguida: respeita a pausa, sem nova tentativa
    assert db.query(MessageLog).filter_by(kind="clue_request").count() == 1

    sender.fail_for.clear()
    tick(db, sender, utcnow() + timedelta(seconds=61))
    assert "Mande uma pista" in sender.texts_to(PHONES[0])[0]


# ---------- registro das pistas ----------


def test_only_messages_after_the_request_are_clues(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    drawn_family(api, sender)
    inbound(api, PHONES[0])  # "oi"
    inbound(api, PHONES[0], "oi de novo")  # antes de o app responder: ainda não é pista
    assert db.scalars(select(Clue)).all() == []
    tick(db, sender)

    inbound(api, PHONES[0], "primeira", msg_id="wamid.a")
    inbound(api, PHONES[0], "primeira", msg_id="wamid.a")  # reenvio da Meta
    inbound(api, PHONES[0], "segunda", msg_id="wamid.b")
    inbound(api, PHONES[0], kind="image")  # só texto vira pista
    assert [c.text for c in db.scalars(select(Clue).order_by(Clue.id))] == ["primeira", "segunda"]


def test_clue_is_linked_to_the_drawn_friend_and_trimmed(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    drawn_family(api, sender)
    say_hi(api, db, sender, PHONES[0])
    inbound(api, PHONES[0], "  Gosto de café  ")

    clue = db.scalars(select(Clue)).one()
    assert clue.text == "Gosto de café"
    assert db.get(Member, clue.receiver_id).phone == receiver_phone(db, PHONES[0])  # type: ignore[union-attr]


# ---------- entrega: o que ocorrer depois, 10 min ou a pista do amigo ----------


def test_clue_waits_for_the_friend_to_send_their_own_clue(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    drawn_family(api, sender)
    giver = PHONES[0]
    friend = receiver_phone(db, giver)

    say_hi(api, db, sender, giver)
    inbound(api, giver, "dica do autor")
    tick(db, sender)  # confirmação ao autor
    assert any("Recebi sua pista" in t for t in sender.texts_to(giver))

    tick(db, sender, after_delay())  # 10 minutos se passaram, mas o amigo não mandou a dele
    assert deliveries(sender, friend) == []

    say_hi(api, db, sender, friend)  # o amigo diz oi e recebe o pedido
    tick(db, sender, after_delay())
    assert deliveries(sender, friend) == []  # ainda sem pista dele

    inbound(api, friend, "dica do amigo")
    tick(db, sender, after_delay())
    assert deliveries(sender, friend) == ["Seu amigo secreto escreveu isso: dica do autor"]

    tick(db, sender, after_delay())  # nada é reenviado
    assert len(deliveries(sender, friend)) == 1


def test_clue_waits_the_ten_minutes_even_if_the_friend_already_wrote(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    drawn_family(api, sender)
    giver = PHONES[0]
    friend = receiver_phone(db, giver)
    say_hi(api, db, sender, friend)
    inbound(api, friend, "dica do amigo")

    say_hi(api, db, sender, giver)
    inbound(api, giver, "dica do autor")
    tick(db, sender)  # dentro dos 10 minutos
    assert deliveries(sender, friend) == []

    tick(db, sender, after_delay())
    assert deliveries(sender, friend) == ["Seu amigo secreto escreveu isso: dica do autor"]


def test_clue_waits_while_the_friends_window_is_closed(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    drawn_family(api, sender)
    giver = PHONES[0]
    friend = receiver_phone(db, giver)
    say_hi(api, db, sender, friend)
    inbound(api, friend, "dica do amigo")
    say_hi(api, db, sender, giver)
    inbound(api, giver, "uma dica")

    member = db.scalars(select(Member).where(Member.phone == friend)).one()
    member.last_inbound_at = utcnow() - timedelta(hours=30)
    db.commit()
    tick(db, sender, after_delay())
    assert deliveries(sender, friend) == []

    inbound(api, friend, "voltei")
    tick(db, sender, after_delay())
    assert "Seu amigo secreto escreveu isso: uma dica" in sender.texts_to(friend)


def test_failed_delivery_is_retried_later(api: TestClient, sender: FakeSender, db: Session) -> None:
    drawn_family(api, sender)
    giver = PHONES[0]
    friend = receiver_phone(db, giver)
    say_hi(api, db, sender, friend)
    inbound(api, friend, "dica do amigo")
    say_hi(api, db, sender, giver)
    inbound(api, giver, "dica")
    giver_id = db.scalars(select(Member.id).where(Member.phone == giver)).one()

    sender.fail_for.add(friend)
    tick(db, sender, after_delay())
    clue = db.scalars(select(Clue).where(Clue.giver_id == giver_id)).one()
    assert clue.sent_at is None and clue.attempts == 1

    sender.fail_for.clear()
    tick(db, sender, after_delay())  # ainda no intervalo de nova tentativa
    assert clue.sent_at is None
    tick(db, sender, after_delay() + timedelta(seconds=61))
    assert clue.sent_at is not None
    assert deliveries(sender, friend) == ["Seu amigo secreto escreveu isso: dica"]


def test_admin_panel_shows_only_counters(api: TestClient, sender: FakeSender, db: Session) -> None:
    drawn_family(api, sender)
    say_hi(api, db, sender, PHONES[0])
    inbound(api, PHONES[0], "texto-secreto-da-pista")

    response = api.get("/api/admin/members", headers=ADMIN_HEADERS)
    assert "texto-secreto-da-pista" not in response.text
    assert "giver" not in response.text and "receiver" not in response.text
    assert response.json()["settings"]["clues"] == {
        "asked": 1,
        "writers": 1,
        "received": 1,
        "delivered": 0,
        "pending": 1,
    }
