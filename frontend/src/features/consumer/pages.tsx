import { useCallback, useEffect, useState } from "react";
import { Minus, Plus, ShoppingBag, Trash2 } from "lucide-react";
import toast from "react-hot-toast";
import { Link, useNavigate, useParams } from "react-router-dom";

import { confirmCheckoutPayment } from "@/lib/api/checkout";
import {
  getCart,
  getConsumerOrder,
  listConsumerOrders,
} from "@/lib/api/consumer";
import {
  CONSUMER_STALE_MS,
  consumerCacheKeys,
  invalidateConsumerCache,
} from "@/lib/consumer-data-cache";
import { removeCartItemOptimistic, updateCartQuantityOptimistic } from "@/lib/cart-sync";
import { useConsumerQuery } from "@/hooks/use-consumer-query";
import { formatCurrency, formatDate, sentenceCase } from "@/lib/utils";
import { useCartStore } from "@/store/cart-store";
import type { CartResponse, ConsumerOrder } from "@/types/api";
import {
  AnimatedPage,
  Badge,
  Button,
  Card,
  EmptyState,
  SectionHeading,
  Skeleton,
  SurfaceTable,
  TableCell,
  TableRow,
} from "@/components/ui/primitives";

export function CartPage() {
  const navigate = useNavigate();

  const fetchCart = useCallback(() => getCart(), []);
  const { data: cartData, loading } = useConsumerQuery<CartResponse>(
    consumerCacheKeys.cart,
    fetchCart,
    { staleMs: CONSUMER_STALE_MS.cart },
  );

  useEffect(() => {
    if (cartData) useCartStore.getState().setCart(cartData);
  }, [cartData]);

  const cart = useCartStore((state) => state.cart);

  async function changeQuantity(productId: string, quantity: number) {
    updateCartQuantityOptimistic(productId, quantity, (message) => {
      toast.error(message);
    });
  }

  async function handleRemove(productId: string) {
    const removed = await removeCartItemOptimistic(productId, (message) => {
      toast.error(message);
    });
    if (removed) {
      toast.success("Item removed.");
    }
  }

  if (loading) {
    return (
      <AnimatedPage>
        <SectionHeading eyebrow="Cart" title="Your Cart" />
        <Skeleton className="h-[320px]" />
      </AnimatedPage>
    );
  }

  if (!cart?.items.length) {
    return (
      <AnimatedPage>
        <SectionHeading eyebrow="Cart" title="Your Cart" />
        <EmptyState
          title="Your cart is empty"
          description="Browse our collection and add products to get started."
          action={
            <Link
              to="/products"
              className="inline-flex items-center gap-2 rounded-md bg-accent px-4 py-2.5 text-sm font-semibold text-base"
            >
              <ShoppingBag className="h-4 w-4" />
              Browse products
            </Link>
          }
        />
      </AnimatedPage>
    );
  }

  return (
    <AnimatedPage className="space-y-8">
      <SectionHeading eyebrow="Cart" title="Your Cart" />

      <div className="grid gap-6 xl:grid-cols-[1.3fr_0.7fr]">
        <div className="space-y-4">
          {cart.items.map((item) => (
            <div
              key={item.product_id}
              className="flex flex-col gap-4 rounded-lg border border-border bg-surface p-4 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="flex items-center gap-4">
                <div className="flex h-16 w-16 flex-shrink-0 items-center justify-center overflow-hidden rounded-md bg-elevated">
                  {item.image_url ? (
                    <img src={item.image_url} alt={item.title} className="h-full w-full object-cover" />
                  ) : (
                    <span className="text-xs text-text-muted">No img</span>
                  )}
                </div>
                <div>
                  <p className="font-medium text-text-primary">{item.title}</p>
                  <p className="text-sm text-accent">{formatCurrency(item.unit_price)} each</p>
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <div className="flex items-center rounded-md border border-border">
                  <button
                    onClick={() => changeQuantity(item.product_id, Math.max(1, item.quantity - 1))}
                    className="px-3 py-2 text-text-muted hover:text-text-primary"
                  >
                    <Minus className="h-4 w-4" />
                  </button>
                  <span className="min-w-10 text-center text-sm font-semibold text-text-primary">{item.quantity}</span>
                  <button
                    onClick={() => changeQuantity(item.product_id, Math.min(item.available_quantity, item.quantity + 1))}
                    className="px-3 py-2 text-text-muted hover:text-text-primary"
                  >
                    <Plus className="h-4 w-4" />
                  </button>
                </div>
                <p className="min-w-24 text-right text-sm font-semibold text-text-primary">
                  {formatCurrency(item.line_total)}
                </p>
                <Button variant="ghost" onClick={() => handleRemove(item.product_id)}>
                  <Trash2 className="h-4 w-4" />
                </Button>
              </div>
            </div>
          ))}
        </div>

        <Card className="h-fit space-y-6">
          <div>
            <p className="text-sm text-text-secondary">Subtotal</p>
            <p className="mt-2 text-3xl font-semibold text-accent">
              {formatCurrency(cart.subtotal)}
            </p>
          </div>
          <div className="space-y-1 text-sm text-text-muted">
            <p>{cart.total_items} items in cart</p>
          </div>
          <Button className="w-full" onClick={() => navigate("/app/checkout")}>
            <ShoppingBag className="h-4 w-4" />
            Proceed to checkout
          </Button>
        </Card>
      </div>
    </AnimatedPage>
  );
}

export function OrdersPage() {
  const fetchOrders = useCallback(() => listConsumerOrders(), []);
  const { data: ordersData, loading } = useConsumerQuery(
    consumerCacheKeys.orders,
    fetchOrders,
    { staleMs: CONSUMER_STALE_MS.orders },
  );
  const orders = ordersData?.items ?? [];

  return (
    <AnimatedPage>
      <SectionHeading eyebrow="Orders" title="Your Orders" description="Track your purchases and their delivery status." />
      {loading ? (
        <Skeleton className="h-[320px]" />
      ) : orders?.length ? (
        <SurfaceTable columns={["Order", "Status", "Payment", "Total", "Date", ""]}>
          {orders.map((order) => (
            <TableRow key={order.id}>
              <TableCell>
                <div>
                  <p className="font-medium text-text-primary">{order.order_number}</p>
                  <p className="text-xs text-text-muted">{order.items.length} items</p>
                </div>
              </TableCell>
              <TableCell>
                <Badge tone={order.status === "delivered" ? "green" : order.status === "cancelled" ? "red" : "yellow"}>
                  {sentenceCase(order.status)}
                </Badge>
              </TableCell>
              <TableCell>
                <Badge tone={order.payment_status === "paid" ? "green" : order.payment_status === "failed" ? "red" : "yellow"}>
                  {sentenceCase(order.payment_status)}
                </Badge>
              </TableCell>
              <TableCell className="font-medium text-text-primary">{formatCurrency(order.total_amount)}</TableCell>
              <TableCell>{formatDate(order.created_at)}</TableCell>
              <TableCell className="text-right space-x-3">
                <Link className="text-sm font-semibold text-accent" to={`/app/orders/${order.id}`}>
                  View
                </Link>
                {order.payment_status === "failed" ? (
                  <Link className="text-sm font-semibold text-accent" to="/app/checkout">
                    Retry
                  </Link>
                ) : null}
              </TableCell>
            </TableRow>
          ))}
        </SurfaceTable>
      ) : (
        <EmptyState
          title="No orders yet"
          description="Once you complete checkout, your orders will appear here."
        />
      )}
    </AnimatedPage>
  );
}

export function OrderDetailPage() {
  const { orderId = "" } = useParams();
  const [syncingPayment, setSyncingPayment] = useState(false);

  const fetchOrder = useCallback(() => getConsumerOrder(orderId), [orderId]);
  const { data: order, loading, setData: setOrder } = useConsumerQuery<ConsumerOrder>(
    consumerCacheKeys.orderDetail(orderId),
    fetchOrder,
    { staleMs: CONSUMER_STALE_MS.orderDetail, deps: [orderId] },
  );

  async function syncPaymentStatus() {
    if (!orderId || syncingPayment) return;
    setSyncingPayment(true);
    try {
      const result = await confirmCheckoutPayment(orderId);
      invalidateConsumerCache(consumerCacheKeys.orderDetail(orderId));
      invalidateConsumerCache(consumerCacheKeys.orders);
      const refreshed = await getConsumerOrder(orderId);
      setOrder(refreshed);
      if (result.payment_status === "paid") {
        toast.success("Payment confirmed.");
      }
    } catch {
      // Stripe may still be processing or payment was not completed.
    } finally {
      setSyncingPayment(false);
    }
  }

  useEffect(() => {
    if (!order || order.payment_status !== "pending") return;
    void syncPaymentStatus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [order?.id, order?.payment_status]);

  if (loading) {
    return (
      <AnimatedPage>
        <Skeleton className="h-[320px]" />
      </AnimatedPage>
    );
  }

  if (!order) {
    return <EmptyState title="Order not found" description="This order could not be loaded." />;
  }

  return (
    <AnimatedPage className="space-y-8">
      <SectionHeading
        eyebrow="Order"
        title={order.order_number}
        action={
          <Badge tone={order.status === "delivered" ? "green" : order.status === "cancelled" ? "red" : "yellow"}>
            {sentenceCase(order.status)}
          </Badge>
        }
      />

      <div className="grid gap-6 lg:grid-cols-[0.8fr_1.2fr]">
        <Card className="space-y-4">
          <div>
            <p className="text-sm text-text-muted">Payment</p>
            <p className="mt-1 font-semibold text-text-primary">{sentenceCase(order.payment_status)}</p>
            {order.payment_status === "pending" ? (
              <Button
                type="button"
                variant="secondary"
                className="mt-3"
                loading={syncingPayment}
                onClick={() => void syncPaymentStatus()}
              >
                Confirm payment
              </Button>
            ) : null}
          </div>
          <div>
            <p className="text-sm text-text-muted">Subtotal</p>
            <p className="mt-1 font-semibold text-text-primary">{formatCurrency(order.subtotal)}</p>
          </div>
          <div>
            <p className="text-sm text-text-muted">Courier charge</p>
            <p className="mt-1 font-semibold text-text-primary">{formatCurrency(order.courier_charge)}</p>
          </div>
          <div>
            <p className="text-sm text-text-muted">Total</p>
            <p className="mt-1 text-2xl font-semibold text-accent">{formatCurrency(order.total_amount)}</p>
          </div>
          {order.address ? (
            <div>
              <p className="text-sm text-text-muted">Delivery address</p>
              <p className="mt-1 text-sm text-text-secondary">
                {order.address.full_name}
                <br />
                {order.address.address_line_1}
                {order.address.address_line_2 ? `, ${order.address.address_line_2}` : ""}
                <br />
                {order.address.city}, {order.address.state} {order.address.postal_code}
              </p>
            </div>
          ) : null}
          <div className="text-sm text-text-muted">
            <p>Placed {formatDate(order.created_at)}</p>
            <p>Updated {formatDate(order.updated_at)}</p>
          </div>
        </Card>

        <div className="space-y-4">
          {order.items.map((item) => (
            <div key={item.id} className="rounded-lg border border-border bg-surface p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="font-medium text-text-primary">{item.product_title}</p>
                  <p className="mt-1 text-sm text-text-muted">{item.seller_name}</p>
                </div>
                <Badge tone={item.status === "delivered" ? "green" : item.status === "cancelled" ? "red" : "yellow"}>
                  {sentenceCase(item.status)}
                </Badge>
              </div>
              <div className="mt-3 grid grid-cols-3 gap-2 text-sm text-text-secondary">
                <p>Qty: {item.quantity}</p>
                <p>Unit: {formatCurrency(item.unit_price)}</p>
                <p className="font-medium text-text-primary">Total: {formatCurrency(item.total_price)}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </AnimatedPage>
  );
}
