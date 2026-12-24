from datetime import datetime, timedelta

# A Meta só aceita texto livre até 24h depois da última mensagem do membro; a margem evita
# decidir "aberto" para uma janela que fecha antes de o envio chegar lá.
CHAT_WINDOW = timedelta(hours=24)
SAFETY_MARGIN = timedelta(minutes=2)


def chat_open_until(last_inbound_at: datetime | None) -> datetime | None:
    return last_inbound_at + CHAT_WINDOW if last_inbound_at else None


def is_chat_open(last_inbound_at: datetime | None, now: datetime) -> bool:
    until = chat_open_until(last_inbound_at)
    return until is not None and now < until - SAFETY_MARGIN
