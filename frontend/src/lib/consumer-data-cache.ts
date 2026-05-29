/** In-memory consumer API cache (per browser tab). Cleared on logout and page refresh. */

const entries = new Map<string, { data: unknown; fetchedAt: number }>();

export const CONSUMER_STALE_MS = {
  products: 60_000,
  productDetail: 2 * 60_000,
  categories: 5 * 60_000,
  cart: 30_000,
  orders: 2 * 60_000,
  orderDetail: 2 * 60_000,
} as const;

export const consumerCacheKeys = {
  homeProducts: "consumer:home-products",
  categories: "consumer:categories",
  cart: "consumer:cart",
  orders: "consumer:orders",
  products: (params: string) => `consumer:products:${params}`,
  productDetail: (id: string) => `consumer:product:${id}`,
  orderDetail: (id: string) => `consumer:order:${id}`,
} as const;

export function getConsumerCache<T>(key: string, staleMs: number): T | undefined {
  const entry = entries.get(key);
  if (!entry) return undefined;
  if (Date.now() - entry.fetchedAt > staleMs) return undefined;
  return entry.data as T;
}

/**
 * Read from cache ignoring staleness — used by stale-while-revalidate to show
 * expired data instantly while a background refresh runs.
 */
export function getConsumerCacheStale<T>(key: string): T | undefined {
  const entry = entries.get(key);
  if (!entry) return undefined;
  return entry.data as T;
}

export function setConsumerCache<T>(key: string, data: T): void {
  entries.set(key, { data, fetchedAt: Date.now() });
}

export function invalidateConsumerCache(key: string): void {
  entries.delete(key);
}

export function invalidateConsumerCacheByPrefix(prefix: string): void {
  for (const key of entries.keys()) {
    if (key.startsWith(prefix)) {
      entries.delete(key);
    }
  }
}

export function clearConsumerCache(): void {
  entries.clear();
}
