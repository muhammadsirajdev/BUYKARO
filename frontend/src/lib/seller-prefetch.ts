import { getSellerBootstrap } from "@/lib/api/seller";
import {
  SELLER_STALE_MS,
  getSellerCache,
  sellerCacheKeys,
  setSellerCache,
} from "@/lib/seller-data-cache";
import { useAuthStore } from "@/store/auth-store";

const ORDERS_PAGE_LIMIT = 15;
const ORDERS_DEFAULT_DAYS = 30;
const PRODUCTS_PAGE_LIMIT = 20;

/**
 * Warm seller dashboard route during sign-in and shell mount.
 * Uses one bootstrap API call, then fans out into the same browser cache keys
 * that SellerDashboardPage / useSellerQuery read.
 */
export function preloadSellerHome(): void {
  void preloadSellerHomeAsync();
}

/** Await during login so /seller renders from cache immediately after redirect. */
export async function preloadSellerHomeAsync(): Promise<void> {
  const userId = useAuthStore.getState().userId;
  if (!userId) return;

  const dashboardKey = sellerCacheKeys.dashboard(userId);
  const productsKey = sellerCacheKeys.products(userId, 1);
  const categoriesKey = sellerCacheKeys.categories;

  const hasDashboard = getSellerCache(dashboardKey, SELLER_STALE_MS.dashboard) !== undefined;
  const hasProducts = getSellerCache(productsKey, SELLER_STALE_MS.products) !== undefined;
  const hasCategories = getSellerCache(categoriesKey, SELLER_STALE_MS.categories) !== undefined;
  if (hasDashboard && hasProducts && hasCategories) return;

  try {
    const bootstrap = await getSellerBootstrap();
    setSellerCache(dashboardKey, bootstrap.dashboard);
    setSellerCache(productsKey, bootstrap.products);
    setSellerCache(categoriesKey, bootstrap.categories);
  } catch {
    // page will surface errors on navigation
  }
}

export async function prefetchSellerDashboard(userId: string): Promise<void> {
  const key = sellerCacheKeys.dashboard(userId);
  if (getSellerCache(key, SELLER_STALE_MS.dashboard) !== undefined) return;
  try {
    const bootstrap = await getSellerBootstrap();
    setSellerCache(key, bootstrap.dashboard);
    setSellerCache(sellerCacheKeys.products(userId, 1), bootstrap.products);
    setSellerCache(sellerCacheKeys.categories, bootstrap.categories);
  } catch {
    // ignore
  }
}

export async function prefetchSellerProducts(userId: string, page = 1): Promise<void> {
  const key = sellerCacheKeys.products(userId, page);
  if (getSellerCache(key, SELLER_STALE_MS.products) !== undefined) return;
  if (page === 1) {
    await prefetchSellerDashboard(userId);
    return;
  }
  try {
    const { listSellerProducts } = await import("@/lib/api/seller");
    setSellerCache(
      key,
      await listSellerProducts({ limit: PRODUCTS_PAGE_LIMIT, offset: (page - 1) * PRODUCTS_PAGE_LIMIT }),
    );
  } catch {
    // ignore
  }
}

export async function prefetchSellerCategories(): Promise<void> {
  const key = sellerCacheKeys.categories;
  if (getSellerCache(key, SELLER_STALE_MS.categories) !== undefined) return;
  try {
    const { listSellerCategories } = await import("@/lib/api/seller");
    setSellerCache(key, await listSellerCategories());
  } catch {
    // ignore
  }
}

export async function prefetchSellerOrders(
  userId: string,
  page = 1,
  days = ORDERS_DEFAULT_DAYS,
): Promise<void> {
  const key = sellerCacheKeys.orders(userId, page, days);
  if (getSellerCache(key, SELLER_STALE_MS.orders) !== undefined) return;
  try {
    const { listSellerOrders } = await import("@/lib/api/seller");
    setSellerCache(
      key,
      await listSellerOrders({
        limit: ORDERS_PAGE_LIMIT,
        offset: (page - 1) * ORDERS_PAGE_LIMIT,
        days,
      }),
    );
  } catch {
    // ignore
  }
}

export async function prefetchSellerOrderDetail(orderId: string): Promise<void> {
  const key = sellerCacheKeys.orderDetail(orderId);
  if (getSellerCache(key, SELLER_STALE_MS.orderDetail) !== undefined) return;
  try {
    const { getSellerOrder } = await import("@/lib/api/seller");
    setSellerCache(key, await getSellerOrder(orderId));
  } catch {
    // ignore
  }
}

export async function prefetchSellerProductDetail(userId: string, productId: string): Promise<void> {
  const key = sellerCacheKeys.productDetail(userId, productId);
  if (getSellerCache(key, SELLER_STALE_MS.productDetail) !== undefined) return;
  try {
    const { getSellerProduct } = await import("@/lib/api/seller");
    setSellerCache(key, await getSellerProduct(productId));
  } catch {
    // ignore
  }
}
