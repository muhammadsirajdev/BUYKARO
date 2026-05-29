import { useCallback, useEffect, useRef, useState } from "react";

import {
  getConsumerCache,
  getConsumerCacheStale,
  setConsumerCache,
} from "@/lib/consumer-data-cache";

type UseConsumerQueryOptions = {
  staleMs: number;
  deps?: readonly unknown[];
};

/**
 * Stale-while-revalidate data hook for consumer pages.
 *
 * 1. If fresh cache exists → return it, skip loading state, still revalidate.
 * 2. If stale (expired) cache exists → return it instantly (no spinner),
 *    revalidate in background, update silently.
 * 3. If no cache at all → show loading state, fetch, cache, render.
 */
export function useConsumerQuery<T>(
  key: string,
  fetcher: () => Promise<T>,
  { staleMs, deps = [] }: UseConsumerQueryOptions,
) {
  const freshCache = getConsumerCache<T>(key, staleMs);
  const staleCache = freshCache ?? getConsumerCacheStale<T>(key);

  const [data, setData] = useState<T | null>(staleCache ?? null);
  const [loading, setLoading] = useState(staleCache === undefined);
  const [error, setError] = useState<unknown>(null);

  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const refresh = useCallback(async () => {
    const fresh = await fetcher();
    setConsumerCache(key, fresh);
    if (mountedRef.current) {
      setData(fresh);
      setError(null);
    }
    return fresh;
  }, [fetcher, key]);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      const cached = getConsumerCache<T>(key, staleMs);
      const stale = cached ?? getConsumerCacheStale<T>(key);

      if (stale !== undefined && cached === undefined) {
        setData(stale);
        setLoading(false);
      } else if (cached === undefined) {
        setLoading(true);
      }

      try {
        const fresh = await fetcher();
        if (!cancelled) {
          setConsumerCache(key, fresh);
          setData(fresh);
          setError(null);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err);
          if (stale === undefined) setData(null);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- deps supplied by caller
  }, [key, staleMs, fetcher, ...deps]);

  return { data, loading, error, setData, refresh };
}
