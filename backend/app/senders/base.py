from dataclasses import dataclass
from typing import Protocol

TEMPLATE_CONFIRMAR_CADASTRO = "confirmar_cadastro"
TEMPLATE_RESULTADO_SORTEIO = "resultado_sorteio"
TEMPLATE_CONFIRMACAO_FINAL = "confirmacao_final"

# Caminho do frontend aberto pelo botão de cada template (o token é o último segmento).
BUTTON_PATHS = {
    TEMPLATE_CONFIRMAR_CADASTRO: "/confirmar/",
    TEMPLATE_RESULTADO_SORTEIO: "/amigo/",
}


@dataclass
class SendResult:
    ok: bool
    provider_message_id: str | None = None
    error: str | None = None


class MessageSender(Protocol):
    def send_template(
        self,
        to_phone: str,
        template: str,
        params: list[str],
        button_token: str | None = None,
    ) -> SendResult:
        """`to_phone` são os 11 dígitos nacionais; o +55 é responsabilidade do sender."""
        ...

    def send_text(self, to_phone: str, body: str) -> SendResult:
        """Texto livre: a Meta só aceita até 24h depois da última mensagem do membro."""
        ...
