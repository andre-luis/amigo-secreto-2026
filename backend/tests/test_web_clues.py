from datetime import timedelta

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Clue, Member, utcnow
from app.services.messaging import process_clues
from tests.conftest import ADMIN_HEADERS, FakeSender
from tests.test_api_flow import PHONES, do_draw, setup_confirmed
from tests.test_clues import receiver_phone


def tokens(api: TestClient, sender: FakeSender) -> dict[str, str]:
    setup_confirmed(api, sender, 3)
    assert do_draw(api).status_code == 200
    api.post("/api/admin/messages/draw", headers=ADMIN_HEADERS)
    return {
        phone: sender.to(phone, "resultado_sorteio")[0].button_token or "" for phone in PHONES[:3]
    }


def write(api: TestClient, token: str, text: str = "gosto de café") -> Response:
    return api.post(f"/api/clues/{token}", json={"text": text})


def release(db: Session) -> None:
    """Pula os 10 minutos de atraso."""
    for clue in db.scalars(select(Clue)):
        clue.send_after = utcnow() - timedelta(seconds=1)
    db.commit()


def test_clue_written_on_the_site_is_stored_for_the_drawn_friend(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    t = tokens(api, sender)
    response = write(api, t[PHONES[0]], "  gosto de café  ")
    assert response.status_code == 201
    assert response.json() == {"sent": ["gosto de café"], "received": [], "can_receive": True}

    clue = db.scalars(select(Clue)).one()
    assert clue.text == "gosto de café" and clue.provider_message_id.startswith("web:")
    assert db.get(Member, clue.receiver_id).phone == receiver_phone(db, PHONES[0])  # type: ignore[union-attr]


def test_received_clues_need_the_delay_and_the_receivers_own_clue(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    t = tokens(api, sender)
    giver = PHONES[0]
    friend = receiver_phone(db, giver)
    write(api, t[giver], "dica do autor")

    release(db)
    mine = api.get(f"/api/clues/{t[friend]}").json()
    assert mine == {"sent": [], "received": [], "can_receive": False}  # ele ainda não escreveu

    write(api, t[friend], "dica do amigo")  # a do autor já passou dos 10 minutos
    friend_view = api.get(f"/api/clues/{t[friend]}").json()
    assert friend_view["received"] == ["dica do autor"] and friend_view["sent"] == ["dica do amigo"]


def test_clue_is_hidden_during_the_ten_minutes(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    t = tokens(api, sender)
    giver = PHONES[0]
    friend = receiver_phone(db, giver)
    write(api, t[friend], "dica do amigo")
    write(api, t[giver], "dica do autor")
    assert api.get(f"/api/clues/{t[friend]}").json()["received"] == []


def test_author_is_never_exposed(api: TestClient, sender: FakeSender, db: Session) -> None:
    t = tokens(api, sender)
    giver = PHONES[0]
    friend = receiver_phone(db, giver)
    write(api, t[giver], "dica")
    write(api, t[friend], "outra")
    release(db)
    text = api.get(f"/api/clues/{t[friend]}").text
    for forbidden in ("giver", "receiver", "Pessoa", "phone", t[giver]):
        assert forbidden not in text


def test_invalid_token_validation_and_limits(api: TestClient, sender: FakeSender) -> None:
    t = tokens(api, sender)
    assert api.get("/api/clues/nao-existe").status_code == 404
    assert write(api, "nao-existe").status_code == 404
    assert write(api, t[PHONES[0]], "   ").status_code == 422
    assert write(api, t[PHONES[0]], "x" * 501).status_code == 422
    # prefixo literal dos templates também é aceito
    assert write(api, "%7B%7B1%7D%7D" + t[PHONES[0]]).status_code == 201


def test_member_can_send_as_many_clues_as_wanted_and_sees_them_all(
    api: TestClient, sender: FakeSender
) -> None:
    t = tokens(api, sender)
    for i in range(30):
        assert write(api, t[PHONES[0]], f"pista {i}").status_code == 201
    mine = api.get(f"/api/clues/{t[PHONES[0]]}").json()
    assert mine["sent"] == [f"pista {i}" for i in range(30)]


def test_sent_clues_are_private_to_the_author(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    t = tokens(api, sender)
    giver = PHONES[0]
    friend = receiver_phone(db, giver)
    write(api, t[giver], "segredo-do-autor")
    write(api, t[friend], "dica do amigo")
    release(db)
    assert "segredo-do-autor" in api.get(f"/api/clues/{t[giver]}").json()["sent"]
    # o destinatário só a vê como pista recebida, nunca na lista de enviadas dele
    view = api.get(f"/api/clues/{t[friend]}").json()
    assert view["sent"] == ["dica do amigo"] and view["received"] == ["segredo-do-autor"]


def test_site_clues_also_count_for_the_chat_delivery(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    t = tokens(api, sender)
    giver = PHONES[0]
    friend = receiver_phone(db, giver)
    write(api, t[friend], "dica do amigo")
    write(api, t[giver], "dica do autor")
    release(db)
    # sem janela de chat aberta, o worker não envia; a pista continua visível no site
    process_clues(db, sender)
    assert sender.texts == []
    assert api.get(f"/api/clues/{t[friend]}").json()["received"] == ["dica do autor"]
