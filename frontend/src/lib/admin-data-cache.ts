/** In-memory admin API cache (per browser tab). Complements server Redis cache. */

const entries = new Map<string, { data: unknown; fetchedAt: number }>();

export const ADMIN_STALE_MS = {
  analytics: 3 * 60_000,
  categories: 5 * 60_000,
  sellers: 2 * 60_000,
  products: 2 * 60_000,
} as const;

export const adminCacheKeys = {
  analytics: "admin:analytics",
  categories: "admin:categories",
  products: "admin:products",
  sellers: (status: string) => `admin:sellers:${status || "all"}`,
} as const;

export function getAdminCache<T>(key: string, staleMs: number): T | undefined {
  const entry = entries.get(key);
  if (!entry) {
    return undefined;
  }
  if (Date.now() - entry.fetchedAt > staleMs) {
    entries.delete(key);
    return undefined;
  }
  return entry.data as T;
}

export function setAdminCache<T>(key: string, data: T): void {
  entries.set(key, { data, fetchedAt: Date.now() });
}

export function invalidateAdminCache(key: string): void {
  entries.delete(key);
}

export function invalidateAdminCacheByPrefix(prefix: string): void {
  for (const key of entries.keys()) {
    if (key.startsWith(prefix)) {
      entries.delete(key);
    }
  }
}

export function clearAdminCache(): void {
  entries.clear();
}
