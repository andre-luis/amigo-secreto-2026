from functools import lru_cache

from app.config import get_settings
from app.senders.base import MessageSender
from app.senders.console import ConsoleSender
from app.senders.whatsapp_cloud import WhatsAppCloudSender


@lru_cache
def get_message_sender() -> MessageSender:
    settings = get_settings()
    if settings.message_sender == "whatsapp_cloud":
        if not settings.whatsapp_token or not settings.whatsapp_phone_number_id:
            raise RuntimeError(
                "MESSAGE_SENDER=whatsapp_cloud exige WHATSAPP_TOKEN e WHATSAPP_PHONE_NUMBER_ID"
            )
        return WhatsAppCloudSender(
            settings.whatsapp_token,
            settings.whatsapp_phone_number_id,
            settings.whatsapp_api_version,
        )
    return ConsoleSender(settings.public_base_url)
