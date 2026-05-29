import { api } from "@/lib/api/client";
import { dedupeRequest, stableRequestKey } from "@/lib/api/dedupe";
import type { Category, PaginatedResponse, Product, SellerBootstrap, SellerDashboard, SellerOrder, SellerProduct } from "@/types/api";

export interface SellerProductPayload {
  title: string;
  description: string;
  price: number;
  quantity: number;
  category_id: string;
}

export interface SellerOrdersQuery {
  limit?: number;
  offset?: number;
  days?: number;
}

export interface SellerProductsQuery {
  limit?: number;
  offset?: number;
}

export async function getSellerBootstrap() {
  return dedupeRequest("seller:bootstrap", async () => {
    const response = await api.get<SellerBootstrap>("/api/v1/seller/bootstrap");
    return response.data;
  });
}

export async function getSellerDashboard() {
  return dedupeRequest("seller:dashboard", async () => {
    const response = await api.get<SellerDashboard>("/api/v1/seller/dashboard");
    return response.data;
  });
}

export async function listSellerCategories() {
  return dedupeRequest("seller:categories", async () => {
    const response = await api.get<Category[]>("/api/v1/seller/categories");
    return response.data;
  });
}

export async function listSellerProducts(params: SellerProductsQuery = {}) {
  const { limit = 20, offset = 0 } = params;
  return dedupeRequest(stableRequestKey("seller:products", { limit, offset }), async () => {
    const response = await api.get<PaginatedResponse<Product>>("/api/v1/seller/products", {
      params: { limit, offset },
    });
    return response.data;
  });
}

export async function getSellerProduct(productId: string) {
  return dedupeRequest(stableRequestKey("seller:product", { productId }), async () => {
    const response = await api.get<SellerProduct>(`/api/v1/seller/products/${productId}`);
    return response.data;
  });
}

export async function createSellerProduct(payload: SellerProductPayload) {
  const response = await api.post<SellerProduct>("/api/v1/seller/products", payload);
  return response.data;
}

export async function updateSellerProduct(productId: string, payload: SellerProductPayload) {
  const response = await api.put<SellerProduct>(`/api/v1/seller/products/${productId}`, payload);
  return response.data;
}

export async function toggleSellerProduct(productId: string) {
  const response = await api.patch<SellerProduct>(`/api/v1/seller/products/${productId}/toggle`);
  return response.data;
}

export async function deleteSellerProduct(productId: string) {
  await api.delete(`/api/v1/seller/products/${productId}`);
}

export async function addSellerProductImage(
  productId: string,
  payload: { image_url: string; alt_text: string | null; sort_order: number },
) {
  const response = await api.post(`/api/v1/seller/products/${productId}/images`, payload);
  return response.data;
}

export async function deleteSellerProductImage(productId: string, imageId: string) {
  await api.delete(`/api/v1/seller/products/${productId}/images/${imageId}`);
}

export async function listSellerOrders(params: SellerOrdersQuery = {}) {
  const { limit = 15, offset = 0, days = 30 } = params;
  return dedupeRequest(stableRequestKey("seller:orders", { limit, offset, days }), async () => {
    const response = await api.get<PaginatedResponse<SellerOrder>>("/api/v1/seller/orders", {
      params: { limit, offset, days },
    });
    return response.data;
  });
}

export async function getSellerOrder(orderId: string) {
  return dedupeRequest(stableRequestKey("seller:order", { orderId }), async () => {
    const response = await api.get<SellerOrder>(`/api/v1/seller/orders/${orderId}`);
    return response.data;
  });
}

export async function markSellerOrderShipped(orderId: string) {
  const response = await api.put<SellerOrder>(`/api/v1/seller/orders/${orderId}/ship`);
  return response.data;
}
