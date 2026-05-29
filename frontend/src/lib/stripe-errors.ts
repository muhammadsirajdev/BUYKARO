const STRIPE_ERROR_MESSAGES: Record<string, string> = {
  card_declined: "Your card was declined. Please try a different card.",
  insufficient_funds: "Insufficient funds. Please try a different card.",
  expired_card: "Your card has expired.",
  incorrect_cvc: "Incorrect CVC code.",
  processing_error: "A processing error occurred. Please try again.",
};

export function mapStripeError(code?: string | null) {
  if (!code) return "Payment failed. Please try again.";
  return STRIPE_ERROR_MESSAGES[code] ?? "Payment failed. Please try again.";
}
