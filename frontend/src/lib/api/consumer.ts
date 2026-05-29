import { api } from "@/lib/api/client";
import { dedupeRequest, stableRequestKey } from "@/lib/api/dedupe";
import type {
  CartResponse,
  Category,
  ConsumerOrder,
  ConsumerOrderQueryResponse,
  Product,
  ProductQueryResponse,
} from "@/types/api";

export interface ProductQueryParams {
  search?: string;
  category_id?: string;
  seller_id?: string;
  sort_by?: "created_at" | "price" | "title";
  sort_order?: "asc" | "desc";
  limit?: number;
  offset?: number;
  randomize?: boolean;
}

export async function getHealth() {
  return dedupeRequest("health", async () => {
    const response = await api.get<{ status: string; service: string }>("/health");
    return response.data;
  });
}

export async function listProducts(params: ProductQueryParams) {
  return dedupeRequest(stableRequestKey("products", params as Record<string, unknown>), async () => {
    const response = await api.get<ProductQueryResponse>("/api/v1/products", { params });
    return response.data;
  });
}

export async function getProduct(productId: string) {
  return dedupeRequest(stableRequestKey("product", { productId }), async () => {
    const response = await api.get<Product>(`/api/v1/products/${productId}`);
    return response.data;
  });
}

export async function getCart() {
  return dedupeRequest("consumer:cart", async () => {
    const response = await api.get<CartResponse>("/api/v1/cart");
    return response.data;
  });
}

export async function addCartItem(product_id: string, quantity: number) {
  const response = await api.post<CartResponse>("/api/v1/cart/items", { product_id, quantity });
  return response.data;
}

export async function updateCartItem(productId: string, quantity: number) {
  const response = await api.put<CartResponse>(`/api/v1/cart/items/${productId}`, { quantity });
  return response.data;
}

export async function removeCartItem(productId: string) {
  await api.delete(`/api/v1/cart/items/${productId}`);
}

export async function listConsumerOrders(limit = 50, offset = 0) {
  return dedupeRequest(stableRequestKey("consumer:orders", { limit, offset }), async () => {
    const response = await api.get<ConsumerOrderQueryResponse>("/api/v1/orders", {
      params: { limit, offset },
    });
    return response.data;
  });
}

export async function getConsumerOrder(orderId: string) {
  return dedupeRequest(stableRequestKey("consumer:order", { orderId }), async () => {
    const response = await api.get<ConsumerOrder>(`/api/v1/orders/${orderId}`);
    return response.data;
  });
}

export async function listPublicCategories() {
  return dedupeRequest("public:categories", async () => {
    const response = await api.get<Category[]>("/api/v1/categories");
    return response.data;
  });
}
