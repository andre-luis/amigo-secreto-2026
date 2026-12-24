import logging
from typing import Any

import httpx

from app.phone import to_e164_without_plus
from app.senders.base import SendResult

logger = logging.getLogger("amigo.sender.whatsapp")

GRAPH_URL = "https://graph.facebook.com"
LANGUAGE = "pt_BR"


class WhatsAppCloudSender:
    def __init__(
        self,
        token: str,
        phone_number_id: str,
        api_version: str,
        client: httpx.Client | None = None,
    ) -> None:
        self._url = f"{GRAPH_URL}/{api_version}/{phone_number_id}/messages"
        self._headers = {"Authorization": f"Bearer {token}"}
        self._client = client or httpx.Client(timeout=10.0)

    def _payload(
        self, to_phone: str, template: str, params: list[str], button_token: str | None
    ) -> dict[str, Any]:
        components: list[dict[str, Any]] = []
        if params:
            components.append(
                {"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}
            )
        if button_token:
            components.append(
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": "0",
                    "parameters": [{"type": "text", "text": button_token}],
                }
            )
        return {
            "messaging_product": "whatsapp",
            "to": to_e164_without_plus(to_phone),
            "type": "template",
            "template": {
                "name": template,
                "language": {"code": LANGUAGE},
                "components": components,
            },
        }

    def send_template(
        self,
        to_phone: str,
        template: str,
        params: list[str],
        button_token: str | None = None,
    ) -> SendResult:
        payload = self._payload(to_phone, template, params, button_token)
        return self._post(payload, template)

    def send_text(self, to_phone: str, body: str) -> SendResult:
        payload = {
            "messaging_product": "whatsapp",
            "to": to_e164_without_plus(to_phone),
            "type": "text",
            "text": {"body": body, "preview_url": False},
        }
        return self._post(payload, "texto")

    def _post(self, payload: dict[str, Any], label: str) -> SendResult:
        response: httpx.Response | None = None
        for attempt in range(2):
            try:
                response = self._client.post(self._url, json=payload, headers=self._headers)
                break
            except httpx.TransportError as exc:
                # Uma nova tentativa só para falhas de rede; erros da API não são repetidos.
                logger.warning("falha de rede ao enviar %s (tentativa %d)", label, attempt + 1)
                if attempt == 1:
                    return SendResult(ok=False, error=f"rede: {exc.__class__.__name__}")
        assert response is not None

        try:
            body = response.json()
        except ValueError:
            body = {}
        if response.is_success:
            messages = body.get("messages") or [{}]
            message_id = messages[0].get("id")
            if message_id:
                return SendResult(ok=True, provider_message_id=message_id)
            return SendResult(ok=False, error="resposta sem id de mensagem")

        error = body.get("error") or {}
        # Só código e tipo: a mensagem de erro da Meta pode incluir o número do destinatário.
        detail = f"HTTP {response.status_code}, código {error.get('code')}"
        logger.error("Cloud API recusou %s: %s", label, detail)
        return SendResult(ok=False, error=detail)
