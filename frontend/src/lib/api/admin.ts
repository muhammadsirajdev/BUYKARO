import { api } from "@/lib/api/client";
import { dedupeRequest, stableRequestKey } from "@/lib/api/dedupe";
import type {
  AdminProduct,
  AdminSeller,
  Category,
  PlatformAnalytics,
  ProductModerationStatus,
  SellerProfileStatus,
} from "@/types/api";

export async function getAnalyticsSummary() {
  return dedupeRequest("admin:analytics:summary", async () => {
    const response = await api.get<PlatformAnalytics>("/api/v1/admin/analytics/summary");
    return response.data;
  });
}

export async function listAdminSellers(status?: SellerProfileStatus | "") {
  return dedupeRequest(stableRequestKey("admin:sellers", { status: status || undefined }), async () => {
    const response = await api.get<AdminSeller[]>("/api/v1/admin/sellers", {
      params: status ? { status } : undefined,
    });
    return response.data;
  });
}

export async function moderateSeller(
  sellerProfileId: string,
  payload: { status: SellerProfileStatus; moderation_notes?: string | null },
) {
  const response = await api.patch<AdminSeller>(`/api/v1/admin/sellers/${sellerProfileId}/status`, payload);
  return response.data;
}

export async function listAdminProducts() {
  return dedupeRequest("admin:products", async () => {
    const response = await api.get<AdminProduct[]>("/api/v1/admin/products");
    return response.data;
  });
}

export async function moderateProduct(
  productId: string,
  payload: { moderation_status: ProductModerationStatus; is_active?: boolean | null },
) {
  const response = await api.patch<AdminProduct>(
    `/api/v1/admin/products/${productId}/moderation`,
    payload,
  );
  return response.data;
}

export async function listAdminCategories() {
  return dedupeRequest("admin:categories", async () => {
    const response = await api.get<Category[]>("/api/v1/admin/categories");
    return response.data;
  });
}

export async function createAdminCategory(name: string) {
  const response = await api.post<Category>("/api/v1/admin/categories", { name });
  return response.data;
}

export async function updateAdminCategory(
  categoryId: string,
  payload: { name?: string | null; is_active?: boolean | null },
) {
  const response = await api.patch<Category>(`/api/v1/admin/categories/${categoryId}`, payload);
  return response.data;
}
