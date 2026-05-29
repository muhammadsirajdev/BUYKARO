from __future__ import annotations

import logging
from uuid import UUID

from app.services.cache_service import dumps_cache
from app.services.chat_cache import ws_room
from app.services.redis_service import get_redis
from app.ws.connection_manager import connection_manager
from app.ws.redis_pubsub import chat_pubsub

logger = logging.getLogger(__name__)


async def deliver_chat_event(
    conversation_id: str | UUID,
    payload: dict,
    *,
    recipient_user_id: UUID | str | None = None,
) -> None:
    """Push a chat event to everyone in the conversation room and directly to the recipient."""
    conv_id = str(conversation_id)
    room = ws_room(conv_id)

    await connection_manager.broadcast_to_room(room, payload)

    if recipient_user_id is not None:
        user_id = str(recipient_user_id)
        await connection_manager.send_to_user(user_id, payload)
        await chat_pubsub.publish_to_user(user_id, payload)

    try:
        redis_conn = await get_redis()
        await redis_conn.publish(room, dumps_cache(payload))
    except Exception:
        logger.warning("Redis conversation publish failed; local delivery already sent", exc_info=True)
