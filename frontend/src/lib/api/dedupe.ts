const inFlightRequests = new Map<string, Promise<unknown>>();

/** Coalesce concurrent identical API calls (e.g. React StrictMode double-mount). */
export function dedupeRequest<T>(key: string, factory: () => Promise<T>): Promise<T> {
  const existing = inFlightRequests.get(key);
  if (existing) {
    return existing as Promise<T>;
  }

  const promise = factory().finally(() => {
    inFlightRequests.delete(key);
  });

  inFlightRequests.set(key, promise);
  return promise;
}

/** Build a stable cache key for parameterized GET requests. */
export function stableRequestKey(prefix: string, params?: Record<string, unknown>): string {
  if (!params) {
    return prefix;
  }

  const entries = Object.entries(params)
    .filter(([, value]) => value !== undefined && value !== null && value !== "")
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([key, value]) => `${key}=${JSON.stringify(value)}`);

  return entries.length ? `${prefix}?${entries.join("&")}` : prefix;
}
