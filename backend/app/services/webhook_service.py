import hashlib
import hmac
import json
from typing import Any

import httpx

from app.core.config import settings


def sign_webhook_payload(payload: dict[str, Any]) -> str:
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    return hmac.new(
        settings.WEBHOOK_SECRET.encode(),
        body.encode(),
        hashlib.sha256,
    ).hexdigest()


async def dispatch_webhook(url: str, payload: dict[str, Any]) -> httpx.Response:
    signature = sign_webhook_payload(payload)
    headers = {
        "Content-Type": "application/json",
        "X-Webhook-Signature": signature,
    }
    async with httpx.AsyncClient(timeout=settings.WEBHOOK_TIMEOUT_SECONDS) as client:
        return await client.post(url, json=payload, headers=headers)


def verify_webhook_signature(payload: dict[str, Any], signature: str) -> bool:
    expected = sign_webhook_payload(payload)
    return hmac.compare_digest(expected, signature)
