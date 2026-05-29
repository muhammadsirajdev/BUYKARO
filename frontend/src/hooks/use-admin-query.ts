import { useCallback, useEffect, useState } from "react";

import { getAdminCache, setAdminCache } from "@/lib/admin-data-cache";

type UseAdminQueryOptions = {
  staleMs: number;
  deps?: readonly unknown[];
};

export function useAdminQuery<T>(
  key: string,
  fetcher: () => Promise<T>,
  { staleMs, deps = [] }: UseAdminQueryOptions,
) {
  const [data, setData] = useState<T | null>(() => getAdminCache<T>(key, staleMs) ?? null);
  const [loading, setLoading] = useState(() => getAdminCache<T>(key, staleMs) === undefined);
  const [error, setError] = useState<unknown>(null);

  const refresh = useCallback(async () => {
    const fresh = await fetcher();
    setAdminCache(key, fresh);
    setData(fresh);
    setError(null);
    return fresh;
  }, [fetcher, key]);

  useEffect(() => {
    const cached = getAdminCache<T>(key, staleMs);
    let cancelled = false;

    async function load() {
      if (cached === undefined) {
        setLoading(true);
      }
      try {
        const fresh = await fetcher();
        if (!cancelled) {
          setAdminCache(key, fresh);
          setData(fresh);
          setError(null);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err);
          if (cached === undefined) {
            setData(null);
          }
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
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
