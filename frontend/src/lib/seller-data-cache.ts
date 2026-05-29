/** In-memory seller API cache (per browser tab). Cleared on logout and page refresh. */

const entries = new Map<string, { data: unknown; fetchedAt: number }>();

export const SELLER_STALE_MS = {
  dashboard: 60_000,
  products: 90_000,
  orders: 120_000,
  orderDetail: 120_000,
  productDetail: 90_000,
  categories: 5 * 60_000,
  lowStock: 5 * 60_000,
} as const;

export const sellerCacheKeys = {
  dashboard: (userId: string) => `seller:dashboard:${userId}`,
  products: (userId: string, page: number) => `seller:products:${userId}:page:${page}`,
  orders: (userId: string, page: number, days: number) =>
    `seller:orders:${userId}:page:${page}:days:${days}`,
  orderDetail: (orderId: string) => `seller:order:${orderId}`,
  productDetail: (userId: string, productId: string) => `seller:product:${userId}:${productId}`,
  categories: "seller:categories",
} as const;

export function getSellerCache<T>(key: string, staleMs: number): T | undefined {
  const entry = entries.get(key);
  if (!entry) return undefined;
  if (Date.now() - entry.fetchedAt > staleMs) return undefined;
  return entry.data as T;
}

/**
 * Read from cache ignoring staleness — used by stale-while-revalidate to show
 * expired data instantly while a background refresh runs.
 */
export function getSellerCacheStale<T>(key: string): T | undefined {
  const entry = entries.get(key);
  if (!entry) return undefined;
  return entry.data as T;
}

export function setSellerCache<T>(key: string, data: T): void {
  entries.set(key, { data, fetchedAt: Date.now() });
}

export function invalidateSellerCache(key: string): void {
  entries.delete(key);
}

export function invalidateSellerCacheByPrefix(prefix: string): void {
  for (const key of entries.keys()) {
    if (key.startsWith(prefix)) {
      entries.delete(key);
    }
  }
}

export function clearSellerCache(): void {
  entries.clear();
}
