from typing import Any

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy.orm import Session

from app.models import Assignment, Member
from tests.conftest import ADMIN_HEADERS, FakeSender

PHONES = ["11911111111", "11922222222", "11933333333", "11944444444"]


def signup(api: TestClient, i: int = 0, **overrides: str) -> Response:
    body = {"name": f"Pessoa {i}", "phone": PHONES[i], "gift_ideas": f"ideia {i}"}
    body.update(overrides)
    return api.post("/api/members", json=body)


def join_token(sender: FakeSender, i: int) -> str:
    token = sender.to(PHONES[i], "confirmar_cadastro")[-1].button_token
    assert token
    return token


def confirm(api: TestClient, sender: FakeSender, i: int) -> Response:
    return api.post(f"/api/confirmations/join/{join_token(sender, i)}")


def admin(api: TestClient) -> dict[str, Any]:
    response = api.get("/api/admin/members", headers=ADMIN_HEADERS)
    assert response.status_code == 200
    result: dict[str, Any] = response.json()
    return result


def setup_confirmed(api: TestClient, sender: FakeSender, n: int = 3) -> list[int]:
    for i in range(n):
        assert signup(api, i).status_code == 201
        assert confirm(api, sender, i).status_code == 200
    return [m["id"] for m in admin(api)["members"]]


def do_draw(api: TestClient) -> Response:
    return api.post("/api/admin/draw", headers=ADMIN_HEADERS)


# ---------- J1: entrada ----------


def test_signup_sends_confirmation_and_confirm_shows_data(
    api: TestClient, sender: FakeSender
) -> None:
    response = signup(api, 0, name="  Ana   Maria ")
    assert response.status_code == 201
    assert response.json() == {"phone_masked": "(11) 91111-1111"}

    message = sender.to(PHONES[0], "confirmar_cadastro")[0]
    assert message.params == ["Ana Maria"]

    first = confirm(api, sender, 0)
    assert first.json() == {
        "name": "Ana Maria",
        "phone_formatted": "(11) 91111-1111",
        "gift_ideas": "ideia 0",
        "status": "confirmed",
    }
    # idempotente
    assert confirm(api, sender, 0).json() == first.json()
    member = admin(api)["members"][0]
    assert member["status"] == "confirmed"
    assert member["created_at"].endswith("Z")


def test_confirm_with_invalid_token_is_404(api: TestClient) -> None:
    response = api.post("/api/confirmations/join/nao-existe")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "TOKEN_INVALID"


def test_links_with_literal_template_placeholder_prefix_still_work(
    api: TestClient, sender: FakeSender
) -> None:
    for i in (0, 1):
        signup(api, i)
        token = join_token(sender, i)
        assert api.post(f"/api/confirmations/join/%7B%7B1%7D%7D{token}").status_code == 200
    do_draw(api)
    api.post("/api/admin/messages/draw", headers=ADMIN_HEADERS)

    draw_token = sender.to(PHONES[0], "resultado_sorteio")[0].button_token
    response = api.post(f"/api/confirmations/draw/%7B%7B1%7D%7D{draw_token}")
    assert response.status_code == 200 and response.json()["status"] == "msg_accepted"
    assert api.post("/api/confirmations/draw/%7B%7B1%7D%7Dinvalido").status_code == 404


def test_get_on_confirmation_link_does_not_confirm(api: TestClient, sender: FakeSender) -> None:
    signup(api, 0)
    api.get(f"/api/confirmations/join/{join_token(sender, 0)}")
    assert admin(api)["members"][0]["status"] == "presented"


def test_signup_validation_errors(api: TestClient) -> None:
    assert signup(api, 0, phone="123").json()["error"]["code"] == "PHONE_INVALID"
    assert signup(api, 0, name="A").json()["error"]["code"] == "VALIDATION_ERROR"
    assert signup(api, 0, gift_ideas="  ").json()["error"]["code"] == "VALIDATION_ERROR"
    assert signup(api, 0, gift_ideas="x" * 301).status_code == 422
    assert signup(api, 0, phone="(11) 91111-1111").status_code == 201


def test_repeated_signup_while_presented_updates_and_resends(
    api: TestClient, sender: FakeSender
) -> None:
    signup(api, 0)
    old = join_token(sender, 0)
    assert signup(api, 0, name="Novo Nome").status_code == 201
    new = join_token(sender, 0)

    assert new != old
    assert api.post(f"/api/confirmations/join/{old}").status_code == 404
    assert confirm(api, sender, 0).json()["name"] == "Novo Nome"
    assert len(admin(api)["members"]) == 1


def test_signup_of_confirmed_number_is_conflict(api: TestClient, sender: FakeSender) -> None:
    setup_confirmed(api, sender, 1)
    response = signup(api, 0)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PHONE_ALREADY_REGISTERED"


def test_signup_send_failure_keeps_member_and_retry_works(
    api: TestClient, sender: FakeSender
) -> None:
    sender.fail_for.add(PHONES[0])
    response = signup(api, 0)
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "MESSAGE_SEND_FAILED"
    members = admin(api)["members"]
    assert members[0]["status"] == "presented" and members[0]["failed_last_message"]

    sender.fail_for.clear()
    assert signup(api, 0).status_code == 201
    assert not admin(api)["members"][0]["failed_last_message"]


def test_frozen_list_blocks_signup(api: TestClient) -> None:
    assert api.get("/api/public/status").json() == {"list_frozen": False, "draw_done": False}
    api.post("/api/admin/list/freeze", headers=ADMIN_HEADERS)
    assert api.get("/api/public/status").json()["list_frozen"] is True

    response = signup(api, 0)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "LIST_FROZEN"
    assert admin(api)["members"] == []

    api.post("/api/admin/list/unfreeze", headers=ADMIN_HEADERS)
    assert signup(api, 0).status_code == 201


def test_signup_is_rate_limited_per_ip(api: TestClient) -> None:
    for i in range(10):
        assert signup(api, 0, name=f"Pessoa {i}").status_code == 201
    response = signup(api, 0)
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "RATE_LIMITED"


# ---------- admin: acesso e gestão ----------


def test_admin_routes_return_404_without_correct_secret(api: TestClient) -> None:
    for headers in ({}, {"X-Admin-Secret": "errado"}, {"X-Admin-Secret": ""}):
        assert api.get("/api/admin/members", headers=headers).status_code == 404
        assert api.post("/api/admin/draw", headers=headers).status_code == 404
        assert api.delete("/api/admin/members/1", headers=headers).status_code == 404


def test_delete_member_removes_exclusions_referencing_him(
    api: TestClient, sender: FakeSender
) -> None:
    ids = setup_confirmed(api, sender, 3)
    api.put(
        f"/api/admin/members/{ids[0]}/exclusions",
        json={"excluded_ids": [ids[1], ids[2]]},
        headers=ADMIN_HEADERS,
    )
    assert api.delete(f"/api/admin/members/{ids[1]}", headers=ADMIN_HEADERS).status_code == 204

    members = {m["id"]: m for m in admin(api)["members"]}
    assert ids[1] not in members
    assert members[ids[0]]["excluded_ids"] == [ids[2]]
    assert api.delete(f"/api/admin/members/{ids[1]}", headers=ADMIN_HEADERS).status_code == 404


def test_exclusions_validation(api: TestClient, sender: FakeSender) -> None:
    ids = setup_confirmed(api, sender, 2)
    url = f"/api/admin/members/{ids[0]}/exclusions"
    assert api.put(url, json={"excluded_ids": [ids[0]]}, headers=ADMIN_HEADERS).status_code == 422
    assert api.put(url, json={"excluded_ids": [9999]}, headers=ADMIN_HEADERS).status_code == 422
    ok = api.put(url, json={"excluded_ids": [ids[1], ids[1]]}, headers=ADMIN_HEADERS)
    assert ok.json() == {"excluded_ids": [ids[1]]}
    cleared = api.put(url, json={"excluded_ids": []}, headers=ADMIN_HEADERS)
    assert cleared.json() == {"excluded_ids": []}


# ---------- J3: sorteio ----------


def test_draw_needs_two_confirmed(api: TestClient, sender: FakeSender) -> None:
    setup_confirmed(api, sender, 1)
    signup(api, 1)  # presented: não conta
    response = do_draw(api)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "NOT_ENOUGH_MEMBERS"


def test_draw_respects_exclusions_freezes_and_runs_once(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    ids = setup_confirmed(api, sender, 4)
    # a, b, c não podem tirar d; d não pode tirar a
    for giver in ids[:3]:
        api.put(
            f"/api/admin/members/{giver}/exclusions",
            json={"excluded_ids": [ids[3]]},
            headers=ADMIN_HEADERS,
        )
    api.put(
        f"/api/admin/members/{ids[3]}/exclusions",
        json={"excluded_ids": [ids[0]]},
        headers=ADMIN_HEADERS,
    )
    # Impossível: ninguém pode tirar o d... então precisa falhar com as 4 pessoas.
    response = do_draw(api)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "DRAW_NOT_FOUND"
    assert admin(api)["settings"]["draw_done"] is False
    assert db.query(Assignment).count() == 0

    api.put(
        f"/api/admin/members/{ids[0]}/exclusions", json={"excluded_ids": []}, headers=ADMIN_HEADERS
    )
    response = do_draw(api)
    assert response.status_code == 200 and response.json() == {"drawn_count": 4}

    view = admin(api)
    assert view["settings"]["list_frozen"] and view["settings"]["draw_done"]
    assert {m["status"] for m in view["members"]} == {"drawed"}
    pairs = {a.giver_id: a.receiver_id for a in db.query(Assignment)}
    assert sorted(pairs) == sorted(pairs.values()) == sorted(ids)
    assert all(g != r for g, r in pairs.items())
    assert pairs[ids[0]] == ids[3]  # único receptor possível para o a: o d
    assert pairs[ids[3]] != ids[0]

    again = do_draw(api)
    assert again.status_code == 409 and again.json()["error"]["code"] == "DRAW_ALREADY_DONE"


def test_nothing_leaks_the_draw_result(api: TestClient, sender: FakeSender, db: Session) -> None:
    setup_confirmed(api, sender, 3)
    do_draw(api)
    text = api.get("/api/admin/members", headers=ADMIN_HEADERS).text
    assert "receiver" not in text and "giver" not in text
    assert "draw_token" not in text and "join_token" not in text


def test_after_draw_admin_cannot_change_the_list(api: TestClient, sender: FakeSender) -> None:
    ids = setup_confirmed(api, sender, 3)
    do_draw(api)
    assert api.delete(f"/api/admin/members/{ids[0]}", headers=ADMIN_HEADERS).status_code == 409
    exclusions = api.put(
        f"/api/admin/members/{ids[0]}/exclusions",
        json={"excluded_ids": [ids[1]]},
        headers=ADMIN_HEADERS,
    )
    assert exclusions.status_code == 409
    assert api.post("/api/admin/list/unfreeze", headers=ADMIN_HEADERS).status_code == 409


def test_presented_member_cannot_join_after_draw(api: TestClient, sender: FakeSender) -> None:
    setup_confirmed(api, sender, 2)
    signup(api, 2)  # fica presented
    do_draw(api)
    response = confirm(api, sender, 2)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DRAW_ALREADY_DONE"
    assert admin(api)["members"][2]["status"] == "presented"


def test_exclusions_towards_non_confirmed_are_ignored(api: TestClient, sender: FakeSender) -> None:
    ids = setup_confirmed(api, sender, 2)
    signup(api, 2)  # presented, id 3
    presented_id = admin(api)["members"][2]["id"]
    api.put(
        f"/api/admin/members/{ids[0]}/exclusions",
        json={"excluded_ids": [presented_id]},
        headers=ADMIN_HEADERS,
    )
    assert do_draw(api).status_code == 200


# ---------- J3/J4/J5: mensagens e confirmações ----------


def test_draw_messages_carry_friend_ideas_and_confirmation_flow(
    api: TestClient, sender: FakeSender, db: Session
) -> None:
    signup(api, 0, gift_ideas="livro\n\ncafé\t  chocolate")
    confirm(api, sender, 0)
    for i in (1, 2):
        signup(api, i)
        confirm(api, sender, i)
    do_draw(api)

    assert api.post("/api/admin/messages/draw", headers=ADMIN_HEADERS).json() == {
        "sent": 3,
        "failed": 0,
    }
    assert {m["status"] for m in admin(api)["members"]} == {"msg_sent"}

    names = {m.phone: m for m in db.query(Member)}
    for i, phone in enumerate(PHONES[:3]):
        message = sender.to(phone, "resultado_sorteio")[0]
        giver = names[phone]
        receiver = db.get(Member, db.get(Assignment, giver.id).receiver_id)  # type: ignore[union-attr]
        assert message.params[0] == giver.name
        assert message.params[1] == receiver.name  # type: ignore[union-attr]
        # sanitizado: sem quebra de linha, tab ou espaços repetidos
        expected = " ".join(receiver.gift_ideas.split())  # type: ignore[union-attr]
        assert message.params[2] == expected
        assert message.button_token == giver.draw_token
        assert i >= 0
    assert "\n" not in "".join(sum((m.params for m in sender.sent), []))

    token = sender.to(PHONES[0], "resultado_sorteio")[0].button_token
    first = api.post(f"/api/confirmations/draw/{token}")
    assert first.status_code == 200
    assert first.json() == {"name": "Pessoa 0", "status": "msg_accepted"}
    assert api.post(f"/api/confirmations/draw/{token}").json() == first.json()
    assert "amigo" not in first.text.lower().replace("msg_accepted", "")


def test_draw_messages_require_draw_and_failures_are_retried_only(
    api: TestClient, sender: FakeSender
) -> None:
    setup_confirmed(api, sender, 3)
    early = api.post("/api/admin/messages/draw", headers=ADMIN_HEADERS)
    assert early.status_code == 409 and early.json()["error"]["code"] == "DRAW_NOT_DONE"

    do_draw(api)
    sender.fail_for.add(PHONES[1])
    result = api.post("/api/admin/messages/draw", headers=ADMIN_HEADERS).json()
    assert result == {"sent": 2, "failed": 1}
    statuses = {m["name"]: m for m in admin(api)["members"]}
    assert statuses["Pessoa 1"]["status"] == "drawed"
    assert statuses["Pessoa 1"]["failed_last_message"] is True

    sender.fail_for.clear()
    before = len(sender.sent)
    assert api.post("/api/admin/messages/draw", headers=ADMIN_HEADERS).json() == {
        "sent": 1,
        "failed": 0,
    }
    assert len(sender.sent) == before + 1
    assert {m["status"] for m in admin(api)["members"]} == {"msg_sent"}


def test_final_confirmation_flow(api: TestClient, sender: FakeSender) -> None:
    setup_confirmed(api, sender, 3)
    do_draw(api)
    api.post("/api/admin/messages/draw", headers=ADMIN_HEADERS)

    def final() -> Response:
        return api.post("/api/admin/messages/final", headers=ADMIN_HEADERS)

    assert admin(api)["settings"]["can_send_final"] is False
    assert final().json()["error"]["code"] == "NOT_ALL_ACCEPTED"

    for phone in PHONES[:3]:
        token = sender.to(phone, "resultado_sorteio")[0].button_token
        api.post(f"/api/confirmations/draw/{token}")

    settings = admin(api)["settings"]
    assert settings["can_send_final"] is True and settings["counts"]["msg_accepted"] == 3

    sender.fail_for.add(PHONES[2])
    partial = final()
    assert partial.json() == {"sent": 2, "failed": 1}
    assert admin(api)["settings"]["final_message_sent_at"] is None

    sender.fail_for.clear()
    assert final().json() == {"sent": 1, "failed": 0}  # só quem faltava
    for phone in PHONES[:3]:
        assert len(sender.to(phone, "confirmacao_final")) == 1

    settings = admin(api)["settings"]
    assert settings["final_message_sent_at"] is not None and settings["can_send_final"] is False
    assert final().json()["error"]["code"] == "FINAL_ALREADY_SENT"


def test_provider_exception_does_not_break_the_request(api: TestClient, sender: FakeSender) -> None:
    def boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("provedor caiu")

    sender.send_template = boom  # type: ignore[assignment, method-assign]
    response = signup(api, 0)
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "MESSAGE_SEND_FAILED"
