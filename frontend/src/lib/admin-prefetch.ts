import {
  getAnalyticsSummary,
  listAdminCategories,
  listAdminProducts,
  listAdminSellers,
} from "@/lib/api/admin";
import {
  ADMIN_STALE_MS,
  adminCacheKeys,
  getAdminCache,
  setAdminCache,
} from "@/lib/admin-data-cache";
import type { SellerProfileStatus } from "@/types/api";

/** Warm analytics + categories when entering admin (lightweight). */
export function prefetchAdminEssentials(): void {
  void prefetchAdminAnalytics();
  void prefetchAdminCategories();
}

export async function prefetchAdminAnalytics(): Promise<void> {
  const key = adminCacheKeys.analytics;
  if (getAdminCache(key, ADMIN_STALE_MS.analytics) !== undefined) {
    return;
  }
  try {
    setAdminCache(key, await getAnalyticsSummary());
  } catch {
    // Page will surface errors on navigation
  }
}

export async function prefetchAdminCategories(): Promise<void> {
  const key = adminCacheKeys.categories;
  if (getAdminCache(key, ADMIN_STALE_MS.categories) !== undefined) {
    return;
  }
  try {
    setAdminCache(key, await listAdminCategories());
  } catch {
    // ignore
  }
}

export async function prefetchAdminSellers(status: SellerProfileStatus | "" = ""): Promise<void> {
  const key = adminCacheKeys.sellers(status);
  if (getAdminCache(key, ADMIN_STALE_MS.sellers) !== undefined) {
    return;
  }
  try {
    setAdminCache(key, await listAdminSellers(status));
  } catch {
    // ignore
  }
}

export async function prefetchAdminProducts(): Promise<void> {
  const key = adminCacheKeys.products;
  if (getAdminCache(key, ADMIN_STALE_MS.products) !== undefined) {
    return;
  }
  try {
    setAdminCache(key, await listAdminProducts());
  } catch {
    // ignore
  }
}
