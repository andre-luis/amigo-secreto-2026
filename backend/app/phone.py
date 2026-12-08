import re

from app.errors import AppError


def normalize_phone(raw: str) -> str:
    """Devolve só os 11 dígitos (DDD + celular) ou levanta PHONE_INVALID."""
    digits = re.sub(r"\D", "", raw)
    if len(digits) != 11 or not 11 <= int(digits[:2]) <= 99 or digits[2] != "9":
        raise AppError(
            422, "PHONE_INVALID", "WhatsApp inválido. Informe o DDD e o número com 9 dígitos."
        )
    return digits


def format_phone(digits: str) -> str:
    return f"({digits[:2]}) {digits[2:7]}-{digits[7:]}"


def to_e164_without_plus(digits: str) -> str:
    return f"55{digits}"
