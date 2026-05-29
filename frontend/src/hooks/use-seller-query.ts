import { useCallback, useEffect, useRef, useState } from "react";

import {
  getSellerCache,
  getSellerCacheStale,
  setSellerCache,
} from "@/lib/seller-data-cache";

type UseSellerQueryOptions = {
  staleMs: number;
  deps?: readonly unknown[];
  enabled?: boolean;
};

/**
 * Stale-while-revalidate data hook for seller pages.
 */
export function useSellerQuery<T>(
  key: string,
  fetcher: () => Promise<T>,
  { staleMs, deps = [], enabled = true }: UseSellerQueryOptions,
) {
  const freshCache = enabled ? getSellerCache<T>(key, staleMs) : undefined;
  const staleCache = enabled ? (freshCache ?? getSellerCacheStale<T>(key)) : undefined;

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
    setSellerCache(key, fresh);
    if (mountedRef.current) {
      setData(fresh);
      setError(null);
    }
    return fresh;
  }, [fetcher, key]);

  useEffect(() => {
    if (!enabled) {
      setLoading(false);
      return;
    }

    let cancelled = false;

    async function load() {
      const cached = getSellerCache<T>(key, staleMs);
      const stale = cached ?? getSellerCacheStale<T>(key);

      if (stale !== undefined && cached === undefined) {
        setData(stale);
        setLoading(false);
      } else if (cached === undefined) {
        setLoading(true);
      }

      try {
        const fresh = await fetcher();
        if (!cancelled) {
          setSellerCache(key, fresh);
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
  }, [key, staleMs, fetcher, enabled, ...deps]);

  return { data, loading, error, setData, refresh };
}
