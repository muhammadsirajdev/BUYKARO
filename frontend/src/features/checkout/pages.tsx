import { useCallback } from "react";
import { useParams, Link } from "react-router-dom";

import { getConsumerOrder } from "@/lib/api/consumer";
import { useConsumerQuery } from "@/hooks/use-consumer-query";
import { consumerCacheKeys, CONSUMER_STALE_MS } from "@/lib/consumer-data-cache";
import { formatCurrency, formatDate } from "@/lib/utils";
import type { ConsumerOrder } from "@/types/api";
import { AnimatedPage, Card, SectionHeading, Skeleton } from "@/components/ui/primitives";
import { AddressForm } from "@/features/checkout/components/AddressForm";
import { OrderSummary } from "@/features/checkout/components/OrderSummary";
import { PaymentForm } from "@/features/checkout/components/PaymentForm";
import { useCheckout } from "@/hooks/use-checkout";

export function CheckoutFlowPage() {
  const checkout = useCheckout();

  return (
    <AnimatedPage className="space-y-8">
      <SectionHeading
        eyebrow="Checkout"
        title={
          checkout.step === "address"
            ? "Delivery address"
            : checkout.step === "summary"
              ? "Order summary"
              : "Payment"
        }
        description={
          checkout.step === "address"
            ? "Enter where your order should be delivered."
            : checkout.step === "summary"
              ? "Review your items and charges before paying."
              : "Complete payment securely with your card."
        }
      />

      {checkout.step === "address" ? (
        <AddressForm onContinue={checkout.goToSummary} loading={checkout.loading} />
      ) : null}

      {checkout.step === "summary" && checkout.summary && checkout.selectedAddress ? (
        <OrderSummary
          summary={checkout.summary}
          address={checkout.selectedAddress}
          onEditAddress={checkout.goToAddress}
          onProceedToPay={checkout.goToPayment}
          loading={checkout.loading}
        />
      ) : null}

      {checkout.step === "payment" && checkout.selectedAddress && checkout.summary ? (
        <PaymentForm
          addressId={checkout.selectedAddress.id}
          totalAmount={checkout.summary.total_amount}
          preparePayment={checkout.preparePayment}
          onBack={() => checkout.goToSummary(checkout.selectedAddress!)}
        />
      ) : null}

      {checkout.paymentError ? <p className="text-sm text-red-400">{checkout.paymentError}</p> : null}

      {checkout.step === "summary" || checkout.step === "payment" ? (
        <Link to="/app/cart" className="inline-block text-sm font-semibold text-accent">
          Back to cart
        </Link>
      ) : null}
    </AnimatedPage>
  );
}

export function OrderConfirmedPage() {
  const { orderId = "" } = useParams();
  const fetchOrder = useCallback(() => getConsumerOrder(orderId), [orderId]);
  const { data: order, loading } = useConsumerQuery<ConsumerOrder>(
    consumerCacheKeys.orderDetail(orderId),
    fetchOrder,
    { staleMs: CONSUMER_STALE_MS.orderDetail, deps: [orderId] },
  );

  return (
    <AnimatedPage className="space-y-8">
      <SectionHeading
        eyebrow="Checkout"
        title="Order confirmed"
        description="Payment received. Your order is now with the seller."
      />
      {loading && !order ? <Skeleton className="h-[220px]" /> : null}
      {order ? (
        <Card className="space-y-4">
          <p className="text-sm text-text-secondary">
            Order <span className="font-semibold text-text-primary">{order.order_number}</span>
          </p>
          <p className="text-2xl font-semibold text-accent">{formatCurrency(order.total_amount)}</p>
          <p className="text-sm text-text-muted">Paid {formatDate(order.paid_at ?? order.created_at)}</p>
          <p className="text-sm text-text-muted">{order.items.length} items · estimated delivery after shipping</p>
        </Card>
      ) : null}
      <div className="flex flex-wrap gap-3">
        <Link
          to="/products"
          className="inline-flex items-center rounded-md bg-accent px-4 py-2.5 text-sm font-semibold text-base"
        >
          Continue shopping
        </Link>
        <Link to="/app/orders" className="inline-flex items-center text-sm font-semibold text-accent">
          View my orders
        </Link>
      </div>
    </AnimatedPage>
  );
}
