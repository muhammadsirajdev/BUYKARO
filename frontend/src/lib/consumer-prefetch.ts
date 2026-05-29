import { getCart, getProduct, listProducts, listPublicCategories } from "@/lib/api/consumer";
import {
  CONSUMER_STALE_MS,
  consumerCacheKeys,
  getConsumerCache,
  setConsumerCache,
} from "@/lib/consumer-data-cache";

/**
 * Warm home-page essentials (products, categories, cart) during sign-in.
 * Called BEFORE auth completes so data is ready when the user lands on home.
 */
export function preloadConsumerHome(): void {
  void prefetchHomeProducts();
  void prefetchCategories();
  void prefetchCart();
}

export async function prefetchHomeProducts(): Promise<void> {
  const key = consumerCacheKeys.homeProducts;
  if (getConsumerCache(key, CONSUMER_STALE_MS.products) !== undefined) return;
  try {
    const data = await listProducts({ limit: 8, offset: 0, randomize: true });
    setConsumerCache(key, data);
  } catch {
    // page will surface errors on navigation
  }
}

export async function prefetchCategories(): Promise<void> {
  const key = consumerCacheKeys.categories;
  if (getConsumerCache(key, CONSUMER_STALE_MS.categories) !== undefined) return;
  try {
    setConsumerCache(key, await listPublicCategories());
  } catch {
    // ignore
  }
}

export async function prefetchCart(): Promise<void> {
  const key = consumerCacheKeys.cart;
  if (getConsumerCache(key, CONSUMER_STALE_MS.cart) !== undefined) return;
  try {
    setConsumerCache(key, await getCart());
  } catch {
    // cart may not exist for fresh accounts
  }
}

/**
 * Prefetch a single product detail. Intended for hover-intent on ProductCard;
 * the caller should debounce with a ~100ms delay before invoking.
 */
export async function prefetchProductDetail(productId: string): Promise<void> {
  const key = consumerCacheKeys.productDetail(productId);
  if (getConsumerCache(key, CONSUMER_STALE_MS.productDetail) !== undefined) return;
  try {
    setConsumerCache(key, await getProduct(productId));
  } catch {
    // ignore
  }
}
