import json
import logging

import httpx

from app.senders.console import ConsoleSender
from app.senders.whatsapp_cloud import WhatsAppCloudSender


def make_sender(handler: httpx.MockTransport) -> WhatsAppCloudSender:
    return WhatsAppCloudSender("tok", "123456", "v21.0", client=httpx.Client(transport=handler))


def test_cloud_sender_builds_template_payload() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["json"] = request.read()
        return httpx.Response(200, json={"messages": [{"id": "wamid.ABC"}]})

    result = make_sender(httpx.MockTransport(handler)).send_template(
        "11912345678", "resultado_sorteio", ["Ana", "Bia", "livro"], "tok-abc"
    )

    assert result.ok and result.provider_message_id == "wamid.ABC"
    assert seen["url"] == "https://graph.facebook.com/v21.0/123456/messages"
    assert seen["auth"] == "Bearer tok"
    payload = json.loads(seen["json"])  # type: ignore[arg-type]
    assert payload["to"] == "5511912345678"
    template = payload["template"]
    assert template["name"] == "resultado_sorteio"
    assert template["language"]["code"] == "pt_BR"
    body, button = template["components"]
    assert [p["text"] for p in body["parameters"]] == ["Ana", "Bia", "livro"]
    assert button["sub_type"] == "url" and button["parameters"][0]["text"] == "tok-abc"


def test_cloud_sender_sends_free_text() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.read())
        assert payload["type"] == "text" and payload["to"] == "5511912345678"
        assert payload["text"] == {"body": "olá\nmundo", "preview_url": False}
        return httpx.Response(200, json={"messages": [{"id": "wamid.T"}]})

    result = make_sender(httpx.MockTransport(handler)).send_text("11912345678", "olá\nmundo")
    assert result.ok and result.provider_message_id == "wamid.T"


def test_console_sender_never_logs_free_text() -> None:
    records: list[str] = []

    class Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record.getMessage())

    logger = logging.getLogger("amigo.sender.console")
    logger.setLevel(logging.INFO)
    handler = Capture()
    logger.addHandler(handler)
    try:
        ConsoleSender("http://x").send_text("11912345678", "PISTA-SECRETA")
    finally:
        logger.removeHandler(handler)
    assert records and "PISTA-SECRETA" not in records[0]


def test_cloud_sender_omits_button_when_no_token() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        components = json.loads(request.read())["template"]["components"]
        assert [c["type"] for c in components] == ["body"]
        return httpx.Response(200, json={"messages": [{"id": "wamid.1"}]})

    assert (
        make_sender(httpx.MockTransport(handler))
        .send_template("11912345678", "confirmacao_final", ["Ana"])
        .ok
    )


def test_cloud_sender_reports_api_error_without_leaking_message() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"error": {"code": 132001, "message": "template em 5511912345678 inexistente"}},
        )

    result = make_sender(httpx.MockTransport(handler)).send_template("11912345678", "x", ["Ana"])
    assert not result.ok
    assert result.error == "HTTP 400, código 132001"
    assert "5511" not in (result.error or "")


def test_cloud_sender_retries_once_on_network_error() -> None:
    calls = {"n": 0}

    def handler(_request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("boom")
        return httpx.Response(200, json={"messages": [{"id": "wamid.2"}]})

    assert make_sender(httpx.MockTransport(handler)).send_template("11912345678", "x", []).ok
    assert calls["n"] == 2


def test_cloud_sender_gives_up_after_second_network_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("lento")

    result = make_sender(httpx.MockTransport(handler)).send_template("11912345678", "x", [])
    assert not result.ok and "ConnectTimeout" in (result.error or "")


def test_cloud_sender_worst_case_body_fits_whatsapp_limit() -> None:
    # Corpo do template resultado_sorteio com nomes de 80 e ideias de 300 caracteres.
    fixed = (
        "Olá, {{1}}! O sorteio foi feito. Seu amigo secreto é *{{2}}*. "
        "Ideias de presente: {{3}}. Toque no botão para confirmar que recebeu."
    )
    for placeholder in ("{{1}}", "{{2}}", "{{3}}"):
        fixed = fixed.replace(placeholder, "")
    assert len(fixed) + 80 + 80 + 300 < 1024


def test_console_sender_hides_draw_result() -> None:
    records: list[str] = []

    class Capture(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record.getMessage())

    logger = logging.getLogger("amigo.sender.console")
    logger.setLevel(logging.INFO)
    handler = Capture()
    logger.addHandler(handler)
    try:
        sender = ConsoleSender("http://localhost:5173/")
        sender.send_template("11912345678", "resultado_sorteio", ["Ana", "SEGREDO", "x"], "tk")
        sender.send_template("11912345678", "confirmar_cadastro", ["Ana"], "tk2")
    finally:
        logger.removeHandler(handler)

    assert "SEGREDO" not in records[0]
    assert "http://localhost:5173/amigo/tk" in records[0]
    assert "http://localhost:5173/confirmar/tk2" in records[1]
