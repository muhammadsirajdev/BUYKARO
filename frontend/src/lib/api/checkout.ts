import { api } from "@/lib/api/client";
import type {
  CheckoutSummary,
  CreatePaymentIntentResponse,
  DeliveryAddress,
} from "@/types/api";

export async function listAddresses() {
  const response = await api.get<DeliveryAddress[]>("/api/v1/addresses");
  return response.data;
}

export async function createAddress(payload: Omit<DeliveryAddress, "id" | "created_at" | "updated_at">) {
  const response = await api.post<DeliveryAddress>("/api/v1/addresses", payload);
  return response.data;
}

export async function updateAddress(addressId: string, payload: Omit<DeliveryAddress, "id" | "created_at" | "updated_at">) {
  const response = await api.put<DeliveryAddress>(`/api/v1/addresses/${addressId}`, payload);
  return response.data;
}

export async function deleteAddress(addressId: string) {
  await api.delete(`/api/v1/addresses/${addressId}`);
}

export async function setDefaultAddress(addressId: string) {
  const response = await api.put<DeliveryAddress>(`/api/v1/addresses/${addressId}/default`);
  return response.data;
}

export async function getCheckoutSummary(addressId: string) {
  const response = await api.post<CheckoutSummary>("/api/v1/checkout/summary", { address_id: addressId });
  return response.data;
}

export async function createPaymentIntent(addressId: string) {
  const response = await api.post<CreatePaymentIntentResponse>("/api/v1/checkout/payment-intent", {
    address_id: addressId,
  });
  return response.data;
}

export async function confirmCheckoutPayment(orderId: string) {
  const response = await api.post<{ order_id: string; payment_status: string; status: string }>(
    "/api/v1/checkout/confirm-payment",
    { order_id: orderId },
  );
  return response.data;
}
