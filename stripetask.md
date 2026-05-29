# BuyKaro — Payment & Order Flow Implementation Plan

## Contents

1. [Checkout Flow — Address & Courier Charges](#1-checkout-flow--address--courier-charges)
2. [Stripe Payment Integration](#2-stripe-payment-integration)
3. [Order Status Changes (Seller Dashboard)](#3-order-status-changes-seller-dashboard)
4. [Environment Variables](#4-environment-variables)
5. [Implementation Order](#5-implementation-order)

---

## 1. Checkout Flow — Address & Courier Charges

### 1.1 What Changes

Previously: customer adds to cart → clicks Order → seller manually approves/disapproves.

New flow:
1. Customer adds items to cart
2. Clicks **Proceed to Checkout**
3. **Address form** shown (must be completed before payment)
4. **Order summary** shows subtotal + 5% courier charge + grand total
5. Customer clicks **Proceed to Pay** → Stripe card payment
6. On successful payment → order created → appears in seller dashboard as **"To Be Shipped"**
7. On failed/cancelled payment → order is NOT created; nothing shown to seller
8. Seller can update status to **"Shipped"**

---

### 1.2 Database Changes

#### New Table: `delivery_addresses`

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| user_id | UUID FK → users | |
| full_name | VARCHAR | |
| phone | VARCHAR | |
| address_line_1 | VARCHAR | |
| address_line_2 | VARCHAR NULLABLE | |
| city | VARCHAR | |
| state | VARCHAR | |
| postal_code | VARCHAR | |
| country | VARCHAR DEFAULT 'PK' | |
| is_default | BOOLEAN DEFAULT false | |
| created_at | TIMESTAMP | |
| updated_at | TIMESTAMP | |

**Index:** `(user_id)`

---

#### Updated Table: `orders`

Add / change these columns:

| Column | Type | Notes |
|---|---|---|
| delivery_address_id | UUID FK → delivery_addresses | Required |
| subtotal | NUMERIC(10,2) | Cart total before charges |
| courier_charge | NUMERIC(10,2) | 5% of subtotal |
| total_amount | NUMERIC(10,2) | subtotal + courier_charge |
| payment_status | ENUM(pending, paid, failed, refunded) DEFAULT pending | |
| payment_intent_id | VARCHAR | Stripe PaymentIntent ID |
| stripe_charge_id | VARCHAR NULLABLE | Stripe Charge ID after capture |
| status | ENUM(to_be_shipped, shipped, delivered, cancelled) | **Replaces old approve/disapprove** |
| paid_at | TIMESTAMP NULLABLE | |

**Remove** old `approved` / `disapproved` boolean columns (or mark deprecated in migration).

**Indexes:** `(payment_status)`, `(status)`, `(payment_intent_id)`

---

#### New Table: `payment_events`

Audit log for all Stripe webhook events.

| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| order_id | UUID FK → orders NULLABLE | |
| stripe_event_id | VARCHAR UNIQUE | Idempotency key |
| event_type | VARCHAR | e.g. `payment_intent.succeeded` |
| payload | JSONB | Raw Stripe event |
| processed_at | TIMESTAMP | |

---

### 1.3 Backend

#### `models/delivery_address.py`
- SQLAlchemy model matching the table above
- Relationship: `user.delivery_addresses`

#### `models/order.py` — Updates
- Add `delivery_address` relationship
- Replace `approved/disapproved` booleans with `status` ENUM
- Add `payment_status`, `payment_intent_id`, `stripe_charge_id`, `courier_charge`, `subtotal`, `total_amount`, `paid_at`

```python
class OrderStatus(str, Enum):
    to_be_shipped = "to_be_shipped"
    shipped       = "shipped"
    delivered     = "delivered"
    cancelled     = "cancelled"

class PaymentStatus(str, Enum):
    pending  = "pending"
    paid     = "paid"
    failed   = "failed"
    refunded = "refunded"
```

#### `schemas/checkout.py`

```
AddressCreate        { full_name, phone, address_line_1, address_line_2, city, state, postal_code, country }
AddressResponse      { id, ...all fields, is_default }
CheckoutSummary      { items[], subtotal, courier_charge_pct: 5, courier_charge, total_amount, address }
CreatePaymentIntent  { address_id, cart_id }  →  { client_secret, payment_intent_id, total_amount }
OrderResponse        { id, status, payment_status, items[], address, subtotal, courier_charge, total_amount, paid_at }
```

#### `services/checkout_service.py`

**`calculate_totals(cart_items)`**
- `subtotal` = sum of (item.price × item.quantity)
- `courier_charge` = round(subtotal × 0.05, 2)
- `total_amount` = subtotal + courier_charge

**`save_or_update_address(user_id, data)`**
- Upsert address; if `is_default=true`, unset all other default addresses for that user first

**`create_payment_intent(user_id, address_id, cart_id)`**
1. Validate address belongs to user
2. Load cart items; call `calculate_totals`
3. Create Stripe `PaymentIntent` with `amount` in paisas, `currency="pkr"`, metadata `{ order_ref, user_id }`
4. Save a draft `Order` row with `payment_status=pending`, `payment_intent_id`
5. Return `{ client_secret, payment_intent_id, total_amount }`

**`confirm_order(payment_intent_id)`**
- Called from Stripe webhook on `payment_intent.succeeded`
- Update order: `payment_status=paid`, `status=to_be_shipped`, `paid_at=now()`
- Clear user's cart
- Notify seller (WebSocket event + optional email if offline)

**`handle_payment_failure(payment_intent_id, reason)`**
- Update order: `payment_status=failed`
- Do NOT update `status` — order stays invisible to seller
- Log to `payment_events`

#### REST Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/api/addresses` | List saved addresses for user |
| POST | `/api/addresses` | Save new address |
| PUT | `/api/addresses/{id}` | Update address |
| DELETE | `/api/addresses/{id}` | Delete address |
| PUT | `/api/addresses/{id}/default` | Set as default |
| POST | `/api/checkout/summary` | Get order summary `{ cart_id, address_id }` → totals |
| POST | `/api/checkout/payment-intent` | Create Stripe PaymentIntent → `{ client_secret }` |

#### Stripe Webhook: `POST /api/webhooks/stripe`

| Event | Action |
|---|---|
| `payment_intent.succeeded` | `confirm_order` → set `paid` + `to_be_shipped` |
| `payment_intent.payment_failed` | `handle_payment_failure` → log reason |
| `charge.refunded` | Set `payment_status=refunded`; set `status=cancelled` |
| `payment_intent.canceled` | Set `payment_status=failed` |

Handler must:
- Verify Stripe signature with `STRIPE_WEBHOOK_SECRET`
- Check `payment_events.stripe_event_id` for duplicates before processing (idempotency)
- Insert row into `payment_events` on every event regardless
- Return `200 OK` immediately; heavy processing via Celery task if needed

---

### 1.4 Frontend

#### Checkout Step Flow

```
Cart Page
  └─ "Proceed to Checkout"
       └─ Step 1: Address Form
            └─ Step 2: Order Summary (subtotal + 5% courier = total)
                 └─ "Proceed to Pay"
                      └─ Step 3: Stripe Card Element
                           ├─ Success → /order-confirmed/{order_id}
                           └─ Failure → inline error; allow retry
```

#### `components/checkout/AddressForm.jsx`
- Fields: Full Name, Phone, Address Line 1, Address Line 2 (optional), City, State, Postal Code, Country
- If user has saved addresses show a selector with "Use this" or "Add New"
- Validate all required fields before enabling Next
- `POST /api/addresses` for new; `PUT` for edits

#### `components/checkout/OrderSummary.jsx`
- List cart items with image, name, qty, price
- Row: **Subtotal** — `PKR X`
- Row: **Courier Charges (5%)** — `PKR Y`
- Row: **Total** — `PKR Z` (bold)
- Shows selected delivery address with an Edit link
- "Proceed to Pay" button advances to payment step

#### `components/checkout/PaymentForm.jsx`
- Mount Stripe `CardElement` from `@stripe/react-stripe-js`
- On submit:
  1. `POST /api/checkout/payment-intent` → `client_secret`
  2. `stripe.confirmCardPayment(client_secret, { payment_method: { card } })`
  3. Success → navigate to `/order-confirmed/{order_id}`
  4. Error → show mapped error message inline; never full-page redirect

#### Error States

| Stripe Error Code | Message Shown to User |
|---|---|
| `card_declined` | "Your card was declined. Please try a different card." |
| `insufficient_funds` | "Insufficient funds. Please try a different card." |
| `expired_card` | "Your card has expired." |
| `incorrect_cvc` | "Incorrect CVC code." |
| `processing_error` | "A processing error occurred. Please try again." |
| Network / fetch failure | "Connection error. Please check your internet and retry." |
| Address missing | Disable "Proceed to Pay"; show validation hints on fields |
| PaymentIntent API failure | "Unable to initiate payment. Please try again." + retry button |

All errors appear inline below the card input. Never lose the filled address on error. Always allow retry.

#### `pages/OrderConfirmed.jsx`
- Order ID, items, total paid, estimated delivery
- "Continue Shopping" button
- "View My Orders" link → `/my-orders`

#### `hooks/useCheckout.js`
State machine: `idle → address → summary → payment → success | error`

Stores: `selectedAddress`, `cartItems`, `totals`, `clientSecret`, `paymentError`

Exposes: `goToAddress`, `goToSummary`, `submitPayment`, `retryPayment`

#### `utils/stripeErrors.js`
```js
export const mapStripeError = (code) => ({
  card_declined:      "Your card was declined.",
  insufficient_funds: "Insufficient funds on this card.",
  expired_card:       "Your card has expired.",
  incorrect_cvc:      "Incorrect CVC.",
  processing_error:   "A processing error occurred. Please try again.",
}[code] ?? "Payment failed. Please try again.");
```

#### React Query Caching
- `/api/addresses` — stale 5 min / cache 10 min
- `/api/checkout/summary` — stale 0 (always fresh)
- PaymentIntent endpoint — no caching

---

## 2. Stripe Payment Integration

### 2.1 Backend Setup

**Install:** `pip install stripe`

#### `config/stripe.py`
```python
import stripe, os

stripe.api_key        = os.getenv("STRIPE_SECRET_KEY")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET")
STRIPE_CURRENCY       = os.getenv("STRIPE_CURRENCY", "pkr")
COURIER_CHARGE_PCT    = float(os.getenv("COURIER_CHARGE_PCT", "0.05"))
```

#### `services/stripe_service.py`

**`create_payment_intent(amount_pkr, metadata)`**
```python
intent = stripe.PaymentIntent.create(
    amount=int(amount_pkr * 100),   # smallest unit (paisas)
    currency=STRIPE_CURRENCY,
    automatic_payment_methods={"enabled": True},
    metadata=metadata,
)
return intent
```

**`verify_webhook(payload, sig_header)`**
```python
return stripe.Webhook.construct_event(payload, sig_header, STRIPE_WEBHOOK_SECRET)
```

**`refund_payment(charge_id, amount=None)`**
```python
return stripe.Refund.create(charge=charge_id, amount=amount)
```

#### Backend Error Handling

Wrap every Stripe call:
```python
try:
    intent = stripe.PaymentIntent.create(...)
except stripe.error.CardError as e:
    raise PaymentError(e.user_message)
except stripe.error.RateLimitError:
    raise PaymentError("Too many requests. Retry shortly.")
except stripe.error.InvalidRequestError as e:
    logger.error(f"Stripe invalid request: {e}")
    raise PaymentError("Payment configuration error.")
except stripe.error.AuthenticationError:
    logger.critical("Stripe API key is invalid!")
    raise PaymentError("Payment service unavailable.")
except stripe.error.APIConnectionError:
    raise PaymentError("Network error reaching payment service.")
except stripe.error.StripeError as e:
    logger.error(f"Stripe error: {e}")
    raise PaymentError("Payment failed. Please try again.")
```

---

### 2.2 Frontend Setup

**Install:** `npm install @stripe/stripe-js @stripe/react-stripe-js`

#### `utils/stripe.js`
```js
import { loadStripe } from "@stripe/stripe-js";
export const stripePromise = loadStripe(import.meta.env.VITE_STRIPE_PUBLISHABLE_KEY);
```

#### Wrap App Root (e.g. `main.jsx`)
```jsx
import { Elements } from "@stripe/react-stripe-js";
import { stripePromise } from "./utils/stripe";

<Elements stripe={stripePromise}>
  <App />
</Elements>
```

#### `PaymentForm.jsx` — Core Payment Logic
```jsx
const stripe   = useStripe();
const elements = useElements();

const handlePay = async () => {
  setLoading(true);
  setError(null);
  try {
    const { data } = await api.post("/api/checkout/payment-intent", { cart_id, address_id });
    const { error } = await stripe.confirmCardPayment(data.client_secret, {
      payment_method: { card: elements.getElement(CardElement) }
    });
    if (error) setError(mapStripeError(error.code));
    else navigate(`/order-confirmed/${data.order_id}`);
  } catch {
    setError("Connection error. Please retry.");
  } finally {
    setLoading(false);
  }
};
```

---

## 3. Order Status Changes (Seller Dashboard)

### 3.1 Summary of Changes

| Before | After |
|---|---|
| Seller sees ALL orders immediately after customer clicks Order | Seller sees order **only after successful Stripe payment** |
| Seller clicks Approve or Disapprove | Seller clicks **"Mark as Shipped"** |
| Statuses: approved / disapproved | Statuses: `to_be_shipped` → `shipped` → `delivered` |

---

### 3.2 Backend Changes

#### `services/order_service.py`

**`get_seller_orders(seller_id)`**
```python
# Only return paid orders — unpaid orders never appear in dashboard
return db.query(Order).filter(
    Order.seller_id    == seller_id,
    Order.payment_status == PaymentStatus.paid
).order_by(Order.created_at.desc()).all()
```

**`mark_as_shipped(order_id, seller_id)`**
1. Verify order belongs to this seller
2. Verify `payment_status == paid`
3. Verify current `status == to_be_shipped`
4. Set `status = shipped`
5. Notify customer via WebSocket event + email (Celery task)

#### REST Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/api/seller/orders` | Paid orders only (to_be_shipped + shipped) |
| GET | `/api/seller/orders/{id}` | Order detail |
| PUT | `/api/seller/orders/{id}/ship` | Mark as shipped |
| GET | `/api/customer/orders` | Customer's own order history |
| GET | `/api/customer/orders/{id}` | Order detail with payment + status |

**Remove:** `PUT /api/orders/{id}/approve` and `PUT /api/orders/{id}/disapprove`

---

### 3.3 Frontend Changes

#### Seller Dashboard — Orders Tab

Order card shows:
- Customer name
- Product(s) ordered
- Delivery address
- Subtotal / Courier Charge / **Total Paid**
- Payment badge: ✅ Paid
- Status badge: `To Be Shipped` or `Shipped`

**Actions:**
- `to_be_shipped` → show **"Mark as Shipped"** button (primary)
- `shipped` → show **"Shipped ✓"** label (disabled, no button)
- No approve / disapprove buttons anywhere

**Empty state:**
> "No new orders yet. Orders appear here once customers complete payment."

#### Seller Notification (Real-Time)

When webhook fires `confirm_order`:
- Publish WebSocket event to seller's notification channel: `{ type: "new_order", order_id, customer_name, product_name, total }`
- Seller dashboard receives event → inserts order at top of list + toast: *"New order from [customer]!"*
- If seller is offline → Celery task sends email after 5 minutes

#### Customer Order History (`/my-orders`)

Each order shows:
- Payment badge: Paid / Pending / Failed
- Status badge: To Be Shipped / Shipped / Delivered
- Items, total, delivery address

If `payment_status == failed` → show **"Retry Payment"** button (re-opens checkout with the same cart pre-filled).

---

### 3.4 Celery Tasks

| Task | Trigger / Schedule |
|---|---|
| `send_new_order_email` | Fired by `confirm_order` webhook; waits 5 min; emails seller if still offline |
| `send_shipped_notification` | Fired by `mark_as_shipped`; emails/notifies customer |

---

## 4. Environment Variables

### Backend `.env`

```env
# ─── Stripe ────────────────────────────────────────────────────────
STRIPE_SECRET_KEY=sk_test_YOUR_SECRET_KEY_HERE
STRIPE_PUBLISHABLE_KEY=pk_test_YOUR_PUBLISHABLE_KEY_HERE
STRIPE_WEBHOOK_SECRET=whsec_YOUR_WEBHOOK_SECRET_HERE
STRIPE_CURRENCY=pkr

# ─── Checkout ──────────────────────────────────────────────────────
COURIER_CHARGE_PCT=0.05

# ─── Redis (confirm these exist) ───────────────────────────────────
REDIS_URL=redis://localhost:6379/0

# ─── Database (confirm these exist) ────────────────────────────────
DATABASE_URL=postgresql://user:password@localhost:5432/buykaro
```

### Backend `.env.example` *(commit this, never the real `.env`)*

```env
STRIPE_SECRET_KEY=sk_test_
STRIPE_PUBLISHABLE_KEY=pk_test_
STRIPE_WEBHOOK_SECRET=whsec_
STRIPE_CURRENCY=pkr
COURIER_CHARGE_PCT=0.05
REDIS_URL=redis://localhost:6379/0
DATABASE_URL=postgresql://user:password@localhost:5432/buykaro
```

### Frontend `.env`

```env
VITE_STRIPE_PUBLISHABLE_KEY=pk_test_YOUR_PUBLISHABLE_KEY_HERE
VITE_API_BASE_URL=http://localhost:8000
```

> **Important:** Add `.env` to `.gitignore`. Only `.env.example` goes into version control.

---

## 5. Implementation Order

### Phase 1 — Database Migrations
- [ ] Create `delivery_addresses` table with index on `user_id`
- [ ] Alter `orders` table: add new columns, new status/payment_status enums, deprecate old approve/disapprove columns
- [ ] Create `payment_events` table with unique index on `stripe_event_id`
- [ ] Run `CREATE INDEX CONCURRENTLY` for new indexes on the existing `orders` table

### Phase 2 — Backend Models & Schemas
- [ ] `models/delivery_address.py`
- [ ] Update `models/order.py` (new enums, new columns, relationships)
- [ ] `schemas/checkout.py` (address, summary, payment intent, order response)

### Phase 3 — Payment Backend
- [ ] `config/stripe.py`
- [ ] `services/stripe_service.py` (create intent, verify webhook, refund)
- [ ] `services/checkout_service.py` (calculate_totals, save_address, create_payment_intent, confirm_order, handle_payment_failure)
- [ ] Address REST endpoints
- [ ] Checkout REST endpoints
- [ ] Stripe webhook endpoint (signature verification + idempotency check)
- [ ] Update `services/order_service.py` — filter by `payment_status=paid`; add `mark_as_shipped`
- [ ] Updated seller/customer order endpoints; remove approve/disapprove endpoints

### Phase 4 — Frontend: Checkout
- [ ] `npm install @stripe/stripe-js @stripe/react-stripe-js`
- [ ] `utils/stripe.js` + wrap app root in `<Elements>`
- [ ] `utils/stripeErrors.js`
- [ ] `hooks/useCheckout.js` state machine
- [ ] `components/checkout/AddressForm.jsx`
- [ ] `components/checkout/OrderSummary.jsx` (5% courier charge row)
- [ ] `components/checkout/PaymentForm.jsx` with CardElement + full error handling
- [ ] `pages/OrderConfirmed.jsx`

### Phase 5 — Frontend: Seller Dashboard & Customer Orders
- [ ] Remove approve/disapprove buttons from seller orders
- [ ] Add "Mark as Shipped" button; status badge updates
- [ ] Filter seller orders to paid-only; empty state message
- [ ] Real-time new-order toast via WebSocket
- [ ] `/my-orders` page with payment + status badges
- [ ] "Retry Payment" button on failed orders

### Phase 6 — Celery Tasks
- [ ] `send_new_order_email` (seller offline notification)
- [ ] `send_shipped_notification` (customer notification)

### Phase 7 — Security & Error Hardening
- [ ] Stripe webhook: reject requests with invalid signature (return 400)
- [ ] Payment event idempotency: skip already-processed `stripe_event_id`
- [ ] Address ownership check: user can only use their own addresses
- [ ] Order ownership check: seller can only ship their own orders
- [ ] Validate `payment_status == paid` before allowing `mark_as_shipped`

### Phase 8 — Testing Checklist
- [ ] Address form: all required fields validated; Next disabled until complete
- [ ] Order summary: 5% courier charge calculated and displayed correctly
- [ ] Successful payment → order appears in seller dashboard as `to_be_shipped`
- [ ] Failed payment → order does NOT appear in seller dashboard
- [ ] All Stripe error codes (declined, insufficient funds, expired, bad CVC) show correct inline messages
- [ ] Retry payment flow works without losing address data
- [ ] Seller marks order as shipped → customer's order page updates
- [ ] Stripe webhook: duplicate `stripe_event_id` ignored silently
- [ ] Stripe webhook: tampered/missing signature returns 400
- [ ] Seller offline email sends after 5 minutes of a new paid order