import logging
import uuid

from app.phone import format_phone
from app.senders.base import BUTTON_PATHS, TEMPLATE_RESULTADO_SORTEIO, SendResult

logger = logging.getLogger("amigo.sender.console")


class ConsoleSender:
    """Só registra no log; usado em desenvolvimento e testes."""

    def __init__(self, public_base_url: str) -> None:
        self._base_url = public_base_url.rstrip("/")

    def send_template(
        self,
        to_phone: str,
        template: str,
        params: list[str],
        button_token: str | None = None,
    ) -> SendResult:
        # O resultado do sorteio nunca vai para o log, nem em desenvolvimento.
        shown = "[omitido]" if template == TEMPLATE_RESULTADO_SORTEIO else params
        link = (
            f"{self._base_url}{BUTTON_PATHS[template]}{button_token}"
            if button_token and template in BUTTON_PATHS
            else None
        )
        logger.info(
            "mensagem para %s template=%s params=%s link=%s",
            format_phone(to_phone),
            template,
            shown,
            link,
        )
        return SendResult(ok=True, provider_message_id=f"console-{uuid.uuid4().hex}")

    def send_text(self, to_phone: str, body: str) -> SendResult:
        # O texto pode ser uma pista: só o tamanho vai para o log.
        logger.info("texto livre para %s (%d caracteres)", format_phone(to_phone), len(body))
        return SendResult(ok=True, provider_message_id=f"console-{uuid.uuid4().hex}")
