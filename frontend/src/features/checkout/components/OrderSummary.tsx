import { formatCurrency } from "@/lib/utils";
import type { CheckoutSummary, DeliveryAddress } from "@/types/api";
import { Button, Card } from "@/components/ui/primitives";

interface OrderSummaryProps {
  summary: CheckoutSummary;
  address: DeliveryAddress;
  onEditAddress: () => void;
  onProceedToPay: () => void;
  loading?: boolean;
}

export function OrderSummary({ summary, address, onEditAddress, onProceedToPay, loading }: OrderSummaryProps) {
  return (
    <div className="grid gap-6 xl:grid-cols-[1.2fr_0.8fr]">
      <div className="space-y-4">
        {summary.items.map((item) => (
          <div key={item.product_id} className="flex items-center gap-4 rounded-lg border border-border bg-surface p-4">
            <div className="flex h-16 w-16 items-center justify-center overflow-hidden rounded-md bg-elevated">
              {item.image_url ? (
                <img src={item.image_url} alt={item.title} className="h-full w-full object-cover" />
              ) : (
                <span className="text-xs text-text-muted">No img</span>
              )}
            </div>
            <div className="flex-1">
              <p className="font-medium text-text-primary">{item.title}</p>
              <p className="text-sm text-text-muted">Qty {item.quantity}</p>
            </div>
            <p className="font-medium text-text-primary">{formatCurrency(item.line_total)}</p>
          </div>
        ))}
      </div>

      <Card className="h-fit space-y-5">
        <div>
          <div className="flex items-center justify-between gap-3">
            <p className="text-sm font-medium text-text-primary">Delivery address</p>
            <button type="button" className="text-sm font-semibold text-accent" onClick={onEditAddress}>
              Edit
            </button>
          </div>
          <p className="mt-2 text-sm text-text-secondary">
            {address.full_name}
            <br />
            {address.address_line_1}
            {address.address_line_2 ? `, ${address.address_line_2}` : ""}
            <br />
            {address.city}, {address.state} {address.postal_code}
          </p>
        </div>

        <div className="space-y-2 text-sm">
          <div className="flex justify-between text-text-secondary">
            <span>Subtotal</span>
            <span>{formatCurrency(summary.subtotal)}</span>
          </div>
          <div className="flex justify-between text-text-secondary">
            <span>Courier charges ({Math.round(summary.courier_charge_pct * 100)}%)</span>
            <span>{formatCurrency(summary.courier_charge)}</span>
          </div>
          <div className="flex justify-between border-t border-border pt-3 text-base font-semibold text-text-primary">
            <span>Total</span>
            <span className="text-accent">{formatCurrency(summary.total_amount)}</span>
          </div>
        </div>

        <Button className="w-full" onClick={onProceedToPay} loading={loading}>
          Proceed to pay
        </Button>
      </Card>
    </div>
  );
}
