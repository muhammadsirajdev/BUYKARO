from __future__ import annotations

import logging
from typing import Any

import stripe

from app.config.stripe import STRIPE_CURRENCY, STRIPE_WEBHOOK_SECRET
from app.core.config import settings

logger = logging.getLogger(__name__)


class PaymentError(Exception):
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


def _ensure_stripe_configured() -> None:
    if not settings.STRIPE_SECRET_KEY.strip():
        raise PaymentError("Payment service unavailable.")


def create_payment_intent(amount_pkr: float, metadata: dict[str, str]) -> stripe.PaymentIntent:
    _ensure_stripe_configured()
    try:
        return stripe.PaymentIntent.create(
            amount=int(round(amount_pkr * 100)),
            currency=STRIPE_CURRENCY,
            automatic_payment_methods={"enabled": True},
            metadata=metadata,
        )
    except stripe.error.CardError as exc:
        raise PaymentError(exc.user_message or "Your card was declined.") from exc
    except stripe.error.RateLimitError as exc:
        raise PaymentError("Too many requests. Retry shortly.") from exc
    except stripe.error.InvalidRequestError as exc:
        logger.error("Stripe invalid request: %s", exc)
        raise PaymentError("Payment configuration error.") from exc
    except stripe.error.AuthenticationError as exc:
        logger.critical("Stripe API key is invalid")
        raise PaymentError("Payment service unavailable.") from exc
    except stripe.error.APIConnectionError as exc:
        raise PaymentError("Network error reaching payment service.") from exc
    except stripe.error.StripeError as exc:
        logger.error("Stripe error: %s", exc)
        raise PaymentError("Payment failed. Please try again.") from exc


def retrieve_payment_intent(payment_intent_id: str) -> stripe.PaymentIntent:
    _ensure_stripe_configured()
    try:
        return stripe.PaymentIntent.retrieve(payment_intent_id)
    except stripe.error.StripeError as exc:
        logger.error("Stripe retrieve error: %s", exc)
        raise PaymentError("Unable to verify payment status.") from exc


def verify_webhook(payload: bytes, sig_header: str) -> dict[str, Any]:
    _ensure_stripe_configured()
    if not STRIPE_WEBHOOK_SECRET.strip():
        raise PaymentError("Webhook secret is not configured.")
    try:
        event = stripe.Webhook.construct_event(payload, sig_header, STRIPE_WEBHOOK_SECRET)
        return event.to_dict(recursive=True, for_json=True)
    except stripe.error.SignatureVerificationError as exc:
        raise PaymentError("Invalid webhook signature.") from exc
    except ValueError as exc:
        raise PaymentError("Invalid webhook payload.") from exc


def refund_payment(charge_id: str, amount: int | None = None) -> stripe.Refund:
    _ensure_stripe_configured()
    try:
        params: dict[str, Any] = {"charge": charge_id}
        if amount is not None:
            params["amount"] = amount
        return stripe.Refund.create(**params)
    except stripe.error.StripeError as exc:
        logger.error("Stripe refund error: %s", exc)
        raise PaymentError("Refund failed.") from exc
