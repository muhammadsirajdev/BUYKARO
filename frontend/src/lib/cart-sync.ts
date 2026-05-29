import { addCartItem, getCart, removeCartItem, updateCartItem } from "@/lib/api/consumer";
import { getErrorMessage } from "@/lib/api/client";
import {
  consumerCacheKeys,
  invalidateConsumerCache,
  setConsumerCache,
} from "@/lib/consumer-data-cache";
import { useCartStore } from "@/store/cart-store";
import type { CartResponse, Product } from "@/types/api";

const SYNC_DELAY_MS = 400;
const debounceTimers = new Map<string, ReturnType<typeof setTimeout>>();
const pendingQuantities = new Map<string, number>();
const inFlightSync = new Map<string, Promise<void>>();
const inFlightAdds = new Map<string, Promise<boolean>>();

export type CartProductSnapshot = {
  id: string;
  title: string;
  price: string;
  quantity: number;
  image_url?: string | null;
};

export function productToCartSnapshot(product: Product): CartProductSnapshot {
  return {
    id: product.id,
    title: product.title,
    price: product.price,
    quantity: product.quantity,
    image_url: product.images[0]?.image_url ?? null,
  };
}

function lineTotal(unitPrice: string, quantity: number): string {
  return (Number(unitPrice) * quantity).toFixed(2);
}

function rebuildCartTotals(items: CartResponse["items"]): Pick<CartResponse, "items" | "subtotal" | "total_items"> {
  const subtotal = items.reduce((sum, item) => sum + Number(item.line_total), 0).toFixed(2);
  const total_items = items.reduce((sum, item) => sum + item.quantity, 0);
  return { items, subtotal, total_items };
}

export function applyCartQuantityUpdate(cart: CartResponse, productId: string, quantity: number): CartResponse {
  const items = cart.items.map((item) =>
    item.product_id === productId
      ? { ...item, quantity, line_total: lineTotal(item.unit_price, quantity) }
      : item,
  );
  return { ...cart, ...rebuildCartTotals(items) };
}

export function applyCartItemRemove(cart: CartResponse, productId: string): CartResponse {
  const items = cart.items.filter((item) => item.product_id !== productId);
  return { ...cart, ...rebuildCartTotals(items) };
}

export function applyCartItemAdd(
  cart: CartResponse | null,
  snapshot: CartProductSnapshot,
  quantity: number,
): CartResponse {
  if (cart) {
    const existing = cart.items.find((item) => item.product_id === snapshot.id);
    if (existing) {
      return applyCartQuantityUpdate(cart, snapshot.id, existing.quantity + quantity);
    }

    const newItem = {
      product_id: snapshot.id,
      title: snapshot.title,
      quantity,
      unit_price: snapshot.price,
      line_total: lineTotal(snapshot.price, quantity),
      available_quantity: snapshot.quantity,
      image_url: snapshot.image_url ?? null,
    };
    return { ...cart, ...rebuildCartTotals([...cart.items, newItem]) };
  }

  const newItem = {
    product_id: snapshot.id,
    title: snapshot.title,
    quantity,
    unit_price: snapshot.price,
    line_total: lineTotal(snapshot.price, quantity),
    available_quantity: snapshot.quantity,
    image_url: snapshot.image_url ?? null,
  };

  return {
    id: "pending",
    consumer_id: "pending",
    items: [newItem],
    total_items: quantity,
    subtotal: lineTotal(snapshot.price, quantity),
    updated_at: new Date().toISOString(),
  };
}

function cacheCart(cart: CartResponse) {
  invalidateConsumerCache(consumerCacheKeys.cart);
  setConsumerCache(consumerCacheKeys.cart, cart);
}

async function refreshCartFromServer() {
  const fresh = await getCart();
  cacheCart(fresh);
  useCartStore.getState().setCart(fresh);
  return fresh;
}

async function flushCartQuantitySync(productId: string, onError?: (message: string) => void) {
  const quantity = pendingQuantities.get(productId);
  if (quantity === undefined) return;

  pendingQuantities.delete(productId);

  const previous = inFlightSync.get(productId);
  if (previous) await previous;

  const syncPromise = (async () => {
    try {
      const nextCart = await updateCartItem(productId, quantity);
      cacheCart(nextCart);
      useCartStore.getState().setCart(nextCart);
    } catch (error) {
      try {
        await refreshCartFromServer();
      } catch {
        // keep optimistic state if refresh also fails
      }
      onError?.(getErrorMessage(error, "Unable to update quantity."));
    }
  })();

  inFlightSync.set(productId, syncPromise);
  try {
    await syncPromise;
  } finally {
    inFlightSync.delete(productId);
  }

  if (pendingQuantities.has(productId)) {
    await flushCartQuantitySync(productId, onError);
  }
}

function scheduleCartQuantitySync(productId: string, quantity: number, onError?: (message: string) => void) {
  pendingQuantities.set(productId, quantity);

  const existing = debounceTimers.get(productId);
  if (existing) clearTimeout(existing);

  debounceTimers.set(
    productId,
    setTimeout(() => {
      debounceTimers.delete(productId);
      void flushCartQuantitySync(productId, onError);
    }, SYNC_DELAY_MS),
  );
}

/** Update quantity instantly in UI, sync to server after user stops clicking. */
export function updateCartQuantityOptimistic(
  productId: string,
  quantity: number,
  onError?: (message: string) => void,
) {
  const cart = useCartStore.getState().cart;
  if (!cart) return;

  const optimistic = applyCartQuantityUpdate(cart, productId, quantity);
  useCartStore.getState().setCart(optimistic);
  cacheCart(optimistic);
  scheduleCartQuantitySync(productId, quantity, onError);
}

/** Add to cart instantly in UI, confirm with server in background. */
export async function addCartItemOptimistic(
  snapshot: CartProductSnapshot,
  quantity: number,
  onError?: (message: string) => void,
): Promise<boolean> {
  const previous = useCartStore.getState().cart;
  const optimistic = applyCartItemAdd(previous, snapshot, quantity);
  useCartStore.getState().setCart(optimistic);
  cacheCart(optimistic);

  const existing = inFlightAdds.get(snapshot.id);
  if (existing) return existing;

  const promise = (async () => {
    try {
      const nextCart = await addCartItem(snapshot.id, quantity);
      cacheCart(nextCart);
      useCartStore.getState().setCart(nextCart);
      return true;
    } catch (error) {
      useCartStore.getState().setCart(previous);
      if (previous) cacheCart(previous);
      else invalidateConsumerCache(consumerCacheKeys.cart);
      onError?.(getErrorMessage(error, "Unable to add to cart."));
      return false;
    } finally {
      inFlightAdds.delete(snapshot.id);
    }
  })();

  inFlightAdds.set(snapshot.id, promise);
  return promise;
}

/** Remove item instantly in UI, then confirm with server. */
export async function removeCartItemOptimistic(
  productId: string,
  onError?: (message: string) => void,
): Promise<boolean> {
  const cart = useCartStore.getState().cart;
  if (!cart) return false;

  const previous = cart;
  const optimistic = applyCartItemRemove(cart, productId);
  const nextCart = optimistic.items.length ? optimistic : null;
  useCartStore.getState().setCart(nextCart);
  if (nextCart) {
    cacheCart(nextCart);
  } else {
    invalidateConsumerCache(consumerCacheKeys.cart);
  }

  try {
    await removeCartItem(productId);
    invalidateConsumerCache(consumerCacheKeys.cart);
    return true;
  } catch (error) {
    useCartStore.getState().setCart(previous);
    cacheCart(previous);
    onError?.(getErrorMessage(error, "Unable to remove item."));
    return false;
  }
}
