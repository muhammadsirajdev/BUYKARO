import stripe

from app.core.config import settings

stripe.api_key = settings.STRIPE_SECRET_KEY
STRIPE_WEBHOOK_SECRET = settings.STRIPE_WEBHOOK_SECRET
STRIPE_CURRENCY = settings.STRIPE_CURRENCY
COURIER_CHARGE_PCT = settings.COURIER_CHARGE_PCT
