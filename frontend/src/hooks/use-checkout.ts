import { useCallback, useMemo, useState } from "react";

import { createPaymentIntent, getCheckoutSummary } from "@/lib/api/checkout";
import { getErrorMessage } from "@/lib/api/client";
import type { CheckoutSummary, DeliveryAddress } from "@/types/api";

export type CheckoutStep = "address" | "summary" | "payment" | "success" | "error";

export function useCheckout() {
  const [step, setStep] = useState<CheckoutStep>("address");
  const [selectedAddress, setSelectedAddress] = useState<DeliveryAddress | null>(null);
  const [summary, setSummary] = useState<CheckoutSummary | null>(null);
  const [clientSecret, setClientSecret] = useState<string | null>(null);
  const [orderId, setOrderId] = useState<string | null>(null);
  const [paymentError, setPaymentError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const goToAddress = useCallback(() => {
    setPaymentError(null);
    setStep("address");
  }, []);

  const goToSummary = useCallback(async (address: DeliveryAddress) => {
    setLoading(true);
    setPaymentError(null);
    try {
      const nextSummary = await getCheckoutSummary(address.id);
      setSelectedAddress(address);
      setSummary(nextSummary);
      setStep("summary");
    } catch (error) {
      setPaymentError(getErrorMessage(error, "Unable to load order summary."));
      setStep("error");
    } finally {
      setLoading(false);
    }
  }, []);

  const goToPayment = useCallback(() => {
    setPaymentError(null);
    setStep("payment");
  }, []);

  const preparePayment = useCallback(async () => {
    if (!selectedAddress) return null;
    setLoading(true);
    setPaymentError(null);
    try {
      const intent = await createPaymentIntent(selectedAddress.id);
      setClientSecret(intent.client_secret);
      setOrderId(intent.order_id);
      return intent;
    } catch (error) {
      setPaymentError(getErrorMessage(error, "Unable to initiate payment. Please try again."));
      return null;
    } finally {
      setLoading(false);
    }
  }, [selectedAddress]);

  const retryPayment = useCallback(() => {
    setPaymentError(null);
    setClientSecret(null);
    setStep("payment");
  }, []);

  const markSuccess = useCallback((confirmedOrderId: string) => {
    setOrderId(confirmedOrderId);
    setStep("success");
  }, []);

  return useMemo(
    () => ({
      step,
      selectedAddress,
      summary,
      clientSecret,
      orderId,
      paymentError,
      loading,
      goToAddress,
      goToSummary,
      goToPayment,
      preparePayment,
      retryPayment,
      markSuccess,
      setPaymentError,
    }),
    [
      step,
      selectedAddress,
      summary,
      clientSecret,
      orderId,
      paymentError,
      loading,
      goToAddress,
      goToSummary,
      goToPayment,
      preparePayment,
      retryPayment,
      markSuccess,
    ],
  );
}
