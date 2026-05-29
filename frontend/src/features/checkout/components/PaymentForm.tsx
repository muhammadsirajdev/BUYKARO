import { useEffect, useState } from "react";
import { CardElement, useElements, useStripe } from "@stripe/react-stripe-js";
import { useNavigate } from "react-router-dom";

import { getErrorMessage } from "@/lib/api/client";
import { confirmCheckoutPayment } from "@/lib/api/checkout";
import { mapStripeError } from "@/lib/stripe-errors";
import { formatCurrency } from "@/lib/utils";
import { Button, Card } from "@/components/ui/primitives";

interface PaymentFormProps {
  addressId: string;
  totalAmount: string;
  preparePayment: () => Promise<{ client_secret: string; order_id: string } | null>;
  onBack: () => void;
}

export function PaymentForm({ addressId, totalAmount, preparePayment, onBack }: PaymentFormProps) {
  const stripe = useStripe();
  const elements = useElements();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [stripeLoadError, setStripeLoadError] = useState<string | null>(null);

  useEffect(() => {
    setError(null);
    setStripeLoadError(null);
  }, [addressId]);

  useEffect(() => {
    if (!import.meta.env.VITE_STRIPE_PUBLISHABLE_KEY?.trim()) {
      setStripeLoadError(
        "Stripe is not configured. Add VITE_STRIPE_PUBLISHABLE_KEY to frontend/.env.local and restart the dev server.",
      );
      return;
    }

    const timer = window.setTimeout(() => {
      if (!stripe) {
        setStripeLoadError("Unable to load Stripe. Check your publishable key and refresh the page.");
      }
    }, 8000);

    return () => window.clearTimeout(timer);
  }, [stripe]);

  const paymentReady = Boolean(stripe && elements);

  async function handlePay() {
    if (!stripe || !elements) return;
    setLoading(true);
    setError(null);

    try {
      const intent = await preparePayment();
      if (!intent) {
        setError("Unable to initiate payment. Please try again.");
        return;
      }

      const card = elements.getElement(CardElement);
      if (!card) {
        setError("Payment form is not ready. Please try again.");
        return;
      }

      const { error: stripeError } = await stripe.confirmCardPayment(intent.client_secret, {
        payment_method: { card },
      });

      if (stripeError) {
        setError(mapStripeError(stripeError.code));
        return;
      }

      await confirmCheckoutPayment(intent.order_id);
      navigate(`/app/order-confirmed/${intent.order_id}`);
    } catch (payError) {
      setError(getErrorMessage(payError, "Connection error. Please check your internet and retry."));
    } finally {
      setLoading(false);
    }
  }

  return (
    <Card className="mx-auto max-w-xl space-y-5">
      <div>
        <p className="text-sm text-text-muted">Amount due</p>
        <p className="mt-1 text-3xl font-semibold text-accent">{formatCurrency(totalAmount)}</p>
      </div>

      <div className="rounded-lg border border-border bg-elevated p-4 min-h-[44px]">
        {stripeLoadError ? (
          <p className="text-sm text-red-400">{stripeLoadError}</p>
        ) : !paymentReady ? (
          <p className="text-sm text-text-muted">Loading secure card form…</p>
        ) : (
          <CardElement
            options={{
              hidePostalCode: true,
              style: {
                base: {
                  color: "#e5e7eb",
                  fontSize: "16px",
                  fontFamily: "system-ui, sans-serif",
                  "::placeholder": { color: "#9ca3af" },
                },
                invalid: { color: "#f87171" },
              },
            }}
          />
        )}
      </div>

      {error ? <p className="text-sm text-red-400">{error}</p> : null}

      <div className="flex flex-wrap gap-3">
        <Button variant="secondary" type="button" onClick={onBack} disabled={loading}>
          Back
        </Button>
        <Button type="button" onClick={handlePay} loading={loading} disabled={!paymentReady || loading}>
          Pay now
        </Button>
        {error ? (
          <Button type="button" variant="secondary" onClick={handlePay} disabled={loading}>
            Retry
          </Button>
        ) : null}
      </div>
    </Card>
  );
}
