# BuyKaro — Complete Developer Guide

This document is the end-to-end developer reference for **BuyKaro**, a multi-vendor marketplace with three actor roles (consumer, seller, admin), real-time chat, and Stripe payment integration.

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [Architecture](#2-architecture)
3. [Local Development Setup](#3-local-development-setup)
4. [Environment Variables](#4-environment-variables)
5. [Actors & Role-Based Access](#5-actors--role-based-access)
6. [Authentication Workflows](#6-authentication-workflows)
7. [Consumer Workflows](#7-consumer-workflows)
8. [Seller Workflows](#8-seller-workflows)
9. [Admin Workflows](#9-admin-workflows)
10. [Chat System](#10-chat-system)
11. [Payment Integration (Stripe)](#11-payment-integration-stripe)
12. [Order Lifecycle](#12-order-lifecycle)
13. [Caching & Redis](#13-caching--redis)
14. [Background Jobs (Celery)](#14-background-jobs-celery)
15. [Frontend Architecture](#15-frontend-architecture)
16. [Backend API Reference](#16-backend-api-reference)
17. [Database Models](#17-database-models)
18. [Key File Map](#18-key-file-map)
19. [Debugging & Common Issues](#19-debugging--common-issues)

---

## 1. System Overview

BuyKaro is a full-stack e-commerce marketplace:

| Layer | Technology |
|-------|------------|
| Frontend | React 18, Vite 7, TypeScript, Tailwind CSS, Zustand, React Router v6 |
| Backend | FastAPI (async), SQLAlchemy 2, Pydantic |
| Database | PostgreSQL (Neon-compatible) via asyncpg |
| Cache / Pub-Sub | Redis 7 |
| Background jobs | Celery (email, chat, order notifications) |
| Payments | Stripe PaymentIntents (embedded card form) |
| Auth | JWT (access + refresh), Google OAuth, email verification |

**Repository layout:**

```
BuyKaro/
├── frontend/          # React SPA
├── backend/           # FastAPI API + WebSocket + Celery workers
│   ├── app/
│   │   ├── routers/   # REST endpoints
│   │   ├── services/  # Business logic
│   │   ├── models/    # SQLAlchemy ORM
│   │   ├── ws/        # WebSocket + Redis pub/sub
│   │   └── workers/   # Celery tasks
│   └── alembic/       # DB migrations (001–006)
└── devguide.md        # This file
```

**API base prefix:** `/api/v1`  
**Health check:** `GET /health`

---

## 2. Architecture

```mermaid
flowchart TB
    subgraph Browser
        React[React SPA]
    end

    subgraph DevProxy["Vite Dev Server (5173)"]
        Proxy["/api → :8000<br/>/health → :8000<br/>ws: true"]
    end

    subgraph Backend["FastAPI (:8000)"]
        REST[REST Routers]
        WS[WebSocket /ws/chat]
        Services[Service Layer]
    end

    subgraph Data
        PG[(PostgreSQL)]
        Redis[(Redis)]
    end

    subgraph External
        Stripe[Stripe API]
        Gmail[Gmail SMTP]
        Google[Google OAuth]
    end

    subgraph Workers
        Celery[Celery Worker<br/>queue: email]
    end

    React --> Proxy --> REST
    React --> Proxy --> WS
    REST --> Services
    WS --> Services
    Services --> PG
    Services --> Redis
    Services --> Stripe
    Stripe -->|webhooks| REST
    REST --> Celery
    Celery --> Redis
    Celery --> Gmail
    REST --> Google
    WS --> Redis
```

**Request flow (typical authenticated API call):**

1. Browser sends request to Vite dev server (same-origin).
2. Vite proxies `/api/*` to FastAPI on port 8000.
3. Axios interceptor attaches `Authorization: Bearer <access_token>`.
4. FastAPI dependency `get_current_user` validates JWT (with Redis session cache + blacklist check).
5. Route handler delegates to a service, reads/writes PostgreSQL, invalidates Redis caches as needed.
6. On 401, frontend auto-refreshes tokens via `POST /auth/refresh` and retries once.

---

## 3. Local Development Setup

### Prerequisites

- Python 3.11+
- Node.js 18+
- PostgreSQL
- Redis 7
- Stripe test account
- (Optional) Google Cloud OAuth credentials
- (Optional) Gmail App Password for email delivery

### 1. Database migrations

```powershell
cd backend
.\venv\Scripts\python.exe -m alembic upgrade head
```

### 2. Backend

```powershell
cd backend
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 3. Celery worker (required for emails)

```powershell
cd backend
.\venv\Scripts\celery.exe -A app.workers.celery_app worker --loglevel=info -Q email
```

### 4. Frontend

```powershell
cd frontend
npm install
npm run dev
```

### 5. Stripe webhooks (local)

Forward Stripe events to the backend:

```powershell
stripe listen --forward-to localhost:8000/api/v1/webhooks/stripe
```

Copy the webhook signing secret into `STRIPE_WEBHOOK_SECRET` in `backend/.env`.

### Processes summary

| Process | Port | Purpose |
|---------|------|---------|
| Frontend (Vite) | 5173 (default) | React SPA + API proxy |
| Backend (Uvicorn) | 8000 | REST + WebSocket |
| Redis | 6379 | Cache, Celery broker, chat pub/sub |
| PostgreSQL | 5432 | Primary data store |
| Celery worker | — | Async email + scheduled tasks |

---

## 4. Environment Variables

### Backend (`backend/.env`)

| Variable | Required | Description |
|----------|----------|-------------|
| `DATABASE_URL` | Yes | PostgreSQL connection string (asyncpg) |
| `SECRET_KEY` | Yes | JWT signing key |
| `REDIS_URL` | Yes | Redis connection (default `redis://localhost:6379/0`) |
| `FRONTEND_URL` | Yes | Frontend origin for CORS, email links, OAuth redirect |
| `GOOGLE_CLIENT_ID` | Yes* | Google OAuth client ID |
| `GOOGLE_CLIENT_SECRET` | Yes* | Google OAuth client secret |
| `GOOGLE_REDIRECT_URI` | No | Defaults to `{FRONTEND_URL}/api/v1/auth/google/callback` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` | For email | Gmail SMTP (App Password required) |
| `FROM_EMAIL` | For email | Sender address |
| `STRIPE_SECRET_KEY` | Yes | Stripe secret key (`sk_test_...`) |
| `STRIPE_PUBLISHABLE_KEY` | Yes | Stripe publishable key |
| `STRIPE_WEBHOOK_SECRET` | Yes | From `stripe listen` or Stripe Dashboard |
| `STRIPE_CURRENCY` | No | Default `pkr` |
| `COURIER_CHARGE_PCT` | No | Default `0.05` (5% courier fee) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | No | Default 30 |
| `REFRESH_TOKEN_EXPIRE_DAYS` | No | Default 7 |

\* Required if Google OAuth is used.

### Frontend (`frontend/.env.local`)

| Variable | Description |
|----------|-------------|
| `VITE_API_BASE_URL` | Leave empty in dev (uses Vite proxy) |
| `VITE_BACKEND_ORIGIN` | Backend origin for WebSocket URL building |
| `VITE_STRIPE_PUBLISHABLE_KEY` | Stripe publishable key for Elements |

### Google OAuth redirect URI

Register this in Google Cloud Console → Authorized redirect URIs:

```text
http://localhost:5173/api/v1/auth/google/callback
```

The callback is served through the Vite proxy, so the URI must match the **frontend** origin, not `:8000`.

---

## 5. Actors & Role-Based Access

BuyKaro has three user roles defined in `UserRole` (`backend/app/models/user.py`):

| Role | Description | Frontend home |
|------|-------------|---------------|
| `consumer` | Browse, cart, checkout, orders, chat with sellers | `/app/orders` |
| `seller` | Manage store, products, orders (after admin approval) | `/seller` |
| `admin` | Moderate sellers/products, manage categories, analytics | `/admin/analytics` |

### Access control matrix

Backend dependencies in `backend/app/dependencies/auth.py`:

| Dependency | Allowed roles | Used by |
|------------|---------------|---------|
| `get_current_user` | Any valid JWT | Chat, profile |
| `require_consumer` | `consumer`, `admin` | Cart, checkout, orders |
| `require_seller` | `seller`, `admin` | Seller dashboard, products, orders |
| `require_admin` | `admin` only | Admin moderation, analytics |

**Important behaviors:**

- **Admin bypass:** Admins pass consumer and seller guards, so they can access `/app` and `/seller` routes.
- **Admin self-registration blocked:** `POST /auth/register` rejects `role=admin`.
- **Seller approval gate:** New sellers get `SellerProfiles.status=pending`. Seller API routes require `status=approved` via `get_seller_profile_for_user(require_approved=True)`.
- **Product visibility:** Public catalog only shows products where `moderation_status=approved`, `is_active=true`, and seller `status=approved`.

### Seller onboarding flow

```mermaid
sequenceDiagram
    participant User
    participant Frontend
    participant API
    participant Admin

    User->>Frontend: Register as seller
    Frontend->>API: POST /auth/register (role=seller)
    API->>API: Create Users + SellerProfiles (pending)
    API->>User: Verification email

    User->>API: POST /auth/verify-email
    User->>API: POST /auth/token (login)

    User->>Frontend: Access /seller
    Frontend->>API: GET /seller/dashboard
    API-->>Frontend: 403 or pending state UI

    Admin->>API: PATCH /admin/sellers/{id}/status (approved)
    User->>API: GET /seller/dashboard
    API-->>Frontend: Full seller dashboard
```

---

## 6. Authentication Workflows

### 6.1 Email registration & verification

**Files:** `backend/app/routers/auth.py`, `frontend/src/features/auth/pages.tsx`

```mermaid
sequenceDiagram
    participant Browser
    participant API
    participant DB
    participant Celery
    participant SMTP

    Browser->>API: POST /auth/register
    API->>DB: INSERT users (is_verified=false)
    API->>DB: INSERT email_verification_tokens (24h)
    alt role=seller
        API->>DB: INSERT seller_profiles (pending)
    end
    API->>Celery: send_verification_email.delay()
    Celery->>SMTP: Send verify link
    API-->>Browser: 201 Created

    Browser->>API: POST /auth/verify-email {token}
    API->>DB: Validate token hash, set is_verified=true
    API-->>Browser: Success → redirect to login
```

**Frontend routes:** `/register/consumer`, `/register/seller`, `/verify-email`

### 6.2 Login (email/password)

**Endpoint:** `POST /api/v1/auth/token` (OAuth2 form: `username=email`, `password`)

**Backend checks (in order):**

1. User exists
2. `is_active=true`
3. Account not locked (`locked_until` expired)
4. Password verified (bcrypt async)
5. `is_verified=true`
6. On 5 failed attempts → lock 15 minutes

**Tokens issued:**

| Token | Lifetime | Storage |
|-------|----------|---------|
| Access JWT | 30 min | Zustand + localStorage (`buykaro-auth`) |
| Refresh token | 7 days | Same; hash stored in PostgreSQL |

**JWT payload:** `{ sub: user_id, role, type: "access", exp }`

**Frontend flow:**

1. `loginUser()` → form-urlencoded POST
2. `setSession()` decodes JWT → sets `role`, `userId`
3. `postSignInRedirect(role)` → consumer `/app`, seller `/seller`, admin `/admin`

### 6.3 Token refresh & logout

**Refresh:** `POST /auth/refresh` with `{ refresh_token }`  
- Rotates refresh token (old one revoked)  
- Issues new access + refresh pair

**Logout:** `POST /auth/logout` with Bearer access token + refresh token body  
- Blacklists access token in Redis (until JWT exp)  
- Revokes refresh token in DB  
- Clears auth session cache

**Frontend auto-refresh:** Axios response interceptor in `frontend/src/lib/api/client.ts` catches 401, calls refresh, retries once, or clears session.

### 6.4 Google OAuth

**Start:** `GET /api/v1/auth/google/login?role=consumer|seller`  
**Callback:** `GET /api/v1/auth/google/callback`

1. Backend stores requested role in session.
2. Google returns user info.
3. Backend creates or links user (`is_verified=true` immediately).
4. Issues JWT + refresh token.
5. Redirects to `{FRONTEND_URL}/auth/callback?access_token=...&refresh_token=...`

**Frontend:** `AuthCallbackPage` reads query params → `setSession()` → role redirect.

### 6.5 Password reset

1. `POST /auth/forgot-password` → generates 6-digit OTP (10 min), hashed in DB, emailed via Celery.
2. `POST /auth/reset-password` → verifies OTP, sets new password hash, revokes all refresh tokens.

**Frontend routes:** `/forgot-password`, `/reset-password`

### 6.6 Protected routes (frontend)

`RequireAuth` in `frontend/src/layouts/shells.tsx`:

1. Wait for Zustand rehydration (`hydrated` flag).
2. No token → redirect `/login`.
3. Role not in allowed list → redirect to `roleHome(role)`.

---

## 7. Consumer Workflows

### 7.1 Browse catalog (public)

**Routes:** `/`, `/products`, `/products/:productId`  
**API:** `GET /products`, `GET /products/{id}`, `GET /categories`

No auth required. Products filtered to approved + active + approved seller.

**Features:** Search, category filter, sort, pagination, product comments.

### 7.2 Cart

**Route:** `/app/cart`  
**API:** `GET/POST/PUT/DELETE /cart/*`

```mermaid
flowchart LR
    A[Add to cart] --> B[Optimistic UI update]
    B --> C[Debounced server sync 400ms]
    C --> D[(PostgreSQL Carts + CartItems)]
    D --> E[Redis cache invalidation]
```

- Unit price snapshotted at add-to-cart time.
- Cart drawer available on public shell for logged-in consumers.
- State: Zustand `cart-store` + `consumer-data-cache`.

### 7.3 Checkout & payment

**Route:** `/app/checkout`  
**Three-step flow** (`frontend/src/features/checkout/pages.tsx`):

| Step | UI | API |
|------|-----|-----|
| 1. Address | `AddressForm` | CRUD `/addresses` |
| 2. Summary | `OrderSummary` | `POST /checkout/summary` |
| 3. Payment | `PaymentForm` (Stripe CardElement) | `POST /checkout/payment-intent` → Stripe → `POST /checkout/confirm-payment` |

See [Payment Integration](#11-payment-integration-stripe) for full payment flow.

**Success route:** `/app/order-confirmed/:orderId`

### 7.4 Orders

**Routes:** `/app/orders`, `/app/orders/:orderId`  
**API:** `GET /orders`, `GET /orders/{id}`

Order detail page auto-calls `confirmCheckoutPayment` if payment is still pending (handles webhook delay).

### 7.5 Chat with seller

From product detail page via `ProductChatButton`, or inbox at `/app/chat`.  
See [Chat System](#10-chat-system).

---

## 8. Seller Workflows

**Base route:** `/seller` (requires approved seller profile)

### 8.1 Dashboard

**Route:** `/seller`  
**API:** `GET /seller/bootstrap`, `GET /seller/dashboard`

Shows stats, low-stock alerts, recent orders. Pending sellers see a gate UI.

### 8.2 Product management

| Action | Route | API |
|--------|-------|-----|
| List products | `/seller` | `GET /seller/products` |
| Create | `/seller/products/new` | `POST /seller/products` |
| Edit | `/seller/products/:id/edit` | `PUT /seller/products/{id}` |
| Toggle active | — | `PATCH /seller/products/{id}/toggle` |
| Delete (soft) | — | `DELETE /seller/products/{id}` |
| Add/remove images | — | `POST/DELETE .../images` |

New products start with `moderation_status=pending` until admin approves.

### 8.3 Order fulfillment

| Action | Route | API |
|--------|-------|-----|
| List paid orders | `/seller/orders` | `GET /seller/orders` |
| Order detail | `/seller/orders/:id` | `GET /seller/orders/{id}` |
| Mark shipped | — | `PUT /seller/orders/{id}/ship` |

Shipping triggers WebSocket notification + email to consumer (Celery).

### 8.4 Seller chat

**Route:** `/seller/chats`  
Same `ChatPage` component as consumer; seller sees conversations for their store.

---

## 9. Admin Workflows

**Base route:** `/admin` (admin role only)

### 9.1 Analytics

**Route:** `/admin/analytics`  
**API:** `GET /admin/analytics/summary`

Platform metrics cached in Redis; prewarmed on backend startup and on interval.

### 9.2 Seller moderation

**Route:** `/admin/sellers`  
**API:** `GET /admin/sellers?status=pending|approved|rejected`  
**Action:** `PATCH /admin/sellers/{id}/status` with `{ status, admin_notes }`

### 9.3 Product moderation

**Route:** `/admin/products`  
**API:** `GET /admin/products` (pending only)  
**Action:** `PATCH /admin/products/{id}/moderation` with `{ moderation_status, is_active }`

### 9.4 Category management

**Route:** `/admin/categories`  
**API:** `POST/GET/PATCH /admin/categories`

Categories are shared across the platform catalog.

---

## 10. Chat System

Real-time messaging between consumers and sellers, scoped per product.

### 10.1 Data model

- **ChatConversations:** Unique per `(consumer_id, seller_profile_id, product_id)`
- **ChatMessages:** Content, sender role, read status, soft delete (`deleted_at`)

### 10.2 Starting a conversation

**Consumer only** (admin can also start chats):

1. `POST /chat/conversations` with `{ product_id }` — creates or returns existing conversation.
2. Rate limit: 30 new conversations/hour (skipped in development).

### 10.3 REST API

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/chat/conversations` | List user's conversations |
| GET | `/chat/conversations/by-product/{product_id}` | Get conversation for product |
| GET | `/chat/conversations/{id}/messages` | Paginated message history |
| POST | `/chat/conversations/{id}/messages` | Send message |
| PUT | `/chat/conversations/{id}/read` | Mark read + read receipt |
| GET | `/chat/unread-count` | Total unread badge count |
| DELETE | `/chat/messages/{id}` | Soft delete |

### 10.4 WebSocket

**Endpoint:** `WS /api/v1/ws/chat?token=<JWT>`

**Files:** `backend/app/ws/chat.py`, `frontend/src/hooks/use-chat-websocket.ts`

```mermaid
flowchart TB
    subgraph Client
        WSClient[WebSocket Client]
        ChatStore[Zustand chat-store]
    end

    subgraph Server
        WSHandler[ws/chat.py]
        ConnMgr[ConnectionManager]
        PubSub[Redis Pub/Sub]
        ChatSvc[chat_service.py]
    end

    WSClient -->|connect + token| WSHandler
    WSHandler --> ConnMgr
    WSHandler --> ChatSvc
    ChatSvc --> PubSub
    PubSub -->|multi-instance fan-out| ConnMgr
    ConnMgr --> WSClient
    WSClient --> ChatStore
```

**Client → Server message types:**

| Type | Action |
|------|--------|
| `pong` | Keepalive response |
| `join` / `leave` | Subscribe/unsubscribe conversation room |
| `send_message` | Send message + receive ack |
| `typing` / `stopped_typing` | Typing indicators |
| `read` | Mark conversation read |
| `fetch_messages` | Paginated history over WS |
| `active` / `inactive` | Conversation focus state |

**Server → Client events:**

| Type | Action |
|------|--------|
| `ping` | Keepalive (client replies `pong`) |
| `new_message` | Incoming message |
| `ack` | Send confirmation |
| `read_receipt` | Messages marked read |
| `typing` / `stopped_typing` | Typing state |
| `new_order` | Seller notification (from order flow) |
| `order_shipped` | Consumer notification |

**Delivery architecture:**

1. **ConnectionManager** — in-process rooms per conversation + per-user sockets.
2. **Redis Pub/Sub** — cross-server fan-out via `ChatPubSubBroker`.
3. **Undelivered queue** — messages queued in Redis when recipient offline; flushed on reconnect.
4. **Online status** — Redis key with 60s TTL, refreshed on ping/pong.

**Rate limits:**

- 10 messages/minute per user
- 30 new conversations/hour (production only)

**Offline notifications:**

- If seller offline when message arrives → Celery task scheduled (5 min delay) to send email.
- Same pattern for new order emails to offline sellers.

### 10.5 Frontend integration

- **ChatProvider** (`components/chat-provider.tsx`) — app-wide wrapper, enables WS for logged-in users.
- **ChatPanel** — message list, send, typing, read receipts.
- **UnreadChatBadge** — nav badge from `GET /chat/unread-count` + WS updates.

---

## 11. Payment Integration (Stripe)

BuyKaro uses **Stripe PaymentIntents** with an embedded card form (Stripe Elements), not Stripe Checkout Sessions.

### 11.1 Key files

| File | Role |
|------|------|
| `backend/app/services/stripe_service.py` | Create/retrieve PaymentIntent, verify webhooks, refunds |
| `backend/app/services/checkout_service.py` | Order lifecycle tied to PaymentIntent |
| `backend/app/services/payment_webhook_service.py` | Stripe event processing |
| `backend/app/routers/webhooks.py` | `POST /webhooks/stripe` |
| `frontend/src/features/checkout/components/PaymentForm.tsx` | Stripe CardElement + confirmCardPayment |
| `frontend/src/lib/stripe.ts` | Stripe.js loader |

### 11.2 End-to-end payment flow

```mermaid
sequenceDiagram
    participant Consumer
    participant Frontend
    participant API
    participant Stripe
    participant DB

    Consumer->>Frontend: Checkout step 3 — Pay
    Frontend->>API: POST /checkout/payment-intent {address_id}
    API->>API: Validate cart + stock
    API->>Stripe: PaymentIntent.create(amount, metadata)
    Stripe-->>API: payment_intent_id + client_secret
    API->>DB: Create Orders (pending) + OrderItems
    API-->>Frontend: client_secret, order_id

    Frontend->>Stripe: confirmCardPayment(client_secret, card)
    Stripe-->>Frontend: succeeded

    par Client confirmation
        Frontend->>API: POST /checkout/confirm-payment {order_id}
        API->>Stripe: retrieve PaymentIntent
        API->>API: confirm_order()
    and Webhook (async)
        Stripe->>API: POST /webhooks/stripe (payment_intent.succeeded)
        API->>API: confirm_order() [idempotent]
    end

    API->>DB: payment_status=paid, decrement inventory, clear cart
    API->>Consumer: WS new_order (sellers), redirect to order-confirmed
```

### 11.3 PaymentIntent creation

`POST /checkout/payment-intent` (`checkout_service.create_payment_intent_for_checkout`):

1. Validate delivery address exists.
2. Load cart items; reject empty cart.
3. Validate stock availability per item.
4. Calculate totals: `subtotal + courier_charge (5%) = total_amount`.
5. Create Stripe PaymentIntent (amount in smallest currency unit: PKR × 100).
6. Create draft `Orders` row with `payment_status=pending`, `status=pending`.
7. Create `OrderItems` rows (price snapshotted from cart).
8. Return `{ client_secret, payment_intent_id, order_id, total_amount }`.

### 11.4 Client-side confirmation

`PaymentForm.tsx`:

1. Calls `preparePayment()` → creates PaymentIntent on server.
2. `stripe.confirmCardPayment(client_secret, { payment_method: { card } })`.
3. On success → `confirmCheckoutPayment(order_id)`.
4. Navigate to `/app/order-confirmed/:orderId`.

### 11.5 Webhook handler

**Endpoint:** `POST /api/v1/webhooks/stripe`  
**Verification:** Stripe signature via `STRIPE_WEBHOOK_SECRET`

| Event | Action |
|-------|--------|
| `payment_intent.succeeded` | `confirm_order()` — idempotent |
| `payment_intent.payment_failed` | `handle_payment_failure()` |
| `payment_intent.canceled` | `handle_payment_failure()` |
| `charge.refunded` | `handle_payment_refund()` |

**Idempotency:** Every event stored in `PaymentEvents` table by `stripe_event_id` (unique). Duplicates skipped.

### 11.6 confirm_order() side effects

When payment succeeds (via client confirm or webhook):

1. Decrement product inventory; deactivate product if qty reaches 0.
2. Set `payment_status=paid`, `status=to_be_shipped`, `paid_at=now`.
3. Clear consumer cart.
4. Invalidate consumer/seller/product caches.
5. Notify sellers via WebSocket + schedule email if offline.

### 11.7 Dual confirmation paths

Both paths call the same `confirm_order()` function:

- **Client path:** Immediate UX after `confirmCardPayment` succeeds.
- **Webhook path:** Reliable async confirmation if client disconnects.

`confirm_order()` is idempotent — if already `paid`, returns existing order.

### 11.8 Local Stripe testing

Use Stripe test cards (e.g. `4242 4242 4242 4242`). Run `stripe listen` to forward webhooks locally.

---

## 12. Order Lifecycle

```mermaid
stateDiagram-v2
    [*] --> pending: PaymentIntent created
    pending --> paid: Payment succeeds
    pending --> failed: Payment fails/canceled
    paid --> to_be_shipped: confirm_order()
    to_be_shipped --> shipped: Seller marks shipped
    shipped --> delivered: (future)
    paid --> refunded: charge.refunded
    refunded --> cancelled
    failed --> [*]
    cancelled --> [*]
```

| Status | Meaning |
|--------|---------|
| `pending` | Draft order, awaiting payment |
| `to_be_shipped` | Paid, awaiting seller fulfillment |
| `shipped` | Seller marked items shipped |
| `delivered` | (Reserved for future use) |
| `cancelled` | Refunded or cancelled |

**Payment status:** `pending` → `paid` | `failed` | `refunded`

**Order number format:** `BK-{10 hex chars uppercased}`

**Multi-seller orders:** One order can contain items from multiple sellers. Each `OrderItem` tracks its own `seller_profile_id` and status. Seller ship action updates only their items.

---

## 13. Caching & Redis

Redis serves multiple roles:

| Use | Key pattern | TTL |
|-----|-------------|-----|
| Auth session cache | `buykaro:consumer:v1:auth_session:{token_hash}` | 300s |
| Access token blacklist | `blacklist:access:{sha256}` | Until JWT exp |
| Consumer cache | `buykaro:consumer:v1:*` | 30–300s |
| Seller cache | `buykaro:seller:v1:*` | 60–300s |
| Admin cache | `buykaro:admin:v1:*` | 30–300s |
| Chat cache | `buykaro:chat:v1:*` | 10–300s |
| Chat rate limits | `buykaro:chat:ratelimit:*` | 60s / 3600s |
| Chat pub/sub channels | `chat:conversation:{id}`, `chat:user:{id}` | — |
| Undelivered WS messages | `buykaro:chat:v1:undelivered:user:{id}` | List |
| Celery broker/backend | Same `REDIS_URL` | — |

**Invalidation:** Services call cache invalidation helpers after writes (orders, cart, products, chat messages).

**Frontend caches:** Module-level stale-while-revalidate caches in `lib/*-data-cache.ts` with prefetch on navigation hover.

---

## 14. Background Jobs (Celery)

**App:** `backend/app/workers/celery_app.py`  
**Queue:** `email`  
**Broker/backend:** Redis

| Task | File | Trigger |
|------|------|---------|
| `send_verification_email` | `email_tasks.py` | Registration |
| `send_password_reset_otp` | `email_tasks.py` | Forgot password |
| `send_new_order_email` | `order_tasks.py` | 5 min after paid order if seller offline |
| `send_shipped_notification` | `order_tasks.py` | Seller marks shipped |
| `send_offline_chat_notification` | `chat_tasks.py` | 5 min after message if seller offline |
| `recalculate_unread_counts` | `chat_tasks.py` | Celery Beat hourly |

**In-process asyncio tasks (not Celery):**

- Neon DB keepalive ping every 4 minutes (`main.py`)
- Admin analytics cache prewarm loop (`main.py`)

---

## 15. Frontend Architecture

### 15.1 Tech stack

Vite 7, React 18, TypeScript, Tailwind CSS 3, Zustand 5, React Router v6, Axios, Stripe Elements, react-hook-form + Zod, Framer Motion, react-hot-toast.

### 15.2 Routing

All routes defined in `frontend/src/routes/router.tsx` with lazy loading.

| Shell | Roles | Base path |
|-------|-------|-----------|
| `PublicShell` | Public | `/` |
| `RequireAuth` + consumer nav | `consumer`, `admin` | `/app` |
| `RequireAuth` + seller nav | `seller`, `admin` | `/seller` |
| `RequireAuth` + admin nav | `admin` | `/admin` |

### 15.3 State management

| Store | File | Persisted | Contents |
|-------|------|-----------|----------|
| Auth | `store/auth-store.ts` | Yes (localStorage) | Tokens, role, userId |
| Cart | `store/cart-store.ts` | No | Cart response, loading |
| Chat | `store/chat-store.ts` | No | Conversations, messages, unread, WS state |
| UI | `store/ui-store.ts` | No | Cart drawer open state |

### 15.4 API integration pattern

1. **`lib/api/client.ts`** — Axios instance, auth header, 401 refresh interceptor.
2. **Domain modules** — `auth.ts`, `consumer.ts`, `seller.ts`, `admin.ts`, `checkout.ts`, `chat.ts`.
3. **`lib/api/dedupe.ts`** — Coalesces concurrent identical GETs.
4. **Custom SWR hooks** — `useConsumerQuery`, `useSellerQuery`, `useAdminQuery`.
5. **Optimistic updates** — Cart (`cart-sync.ts`), chat store.

### 15.5 Feature module layout

```
frontend/src/features/
├── auth/       # Login, register, verify, reset, OAuth callback
├── catalog/    # Home, product listing, product detail
├── consumer/   # Cart, orders
├── checkout/   # Address, summary, Stripe payment
├── chat/       # Inbox, chat panel, product chat button
├── seller/     # Dashboard, products, orders, chats
└── admin/      # Analytics, sellers, products, categories
```

---

## 16. Backend API Reference

All endpoints prefixed with `/api/v1`.

### Auth (`/auth`)

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/auth/register` | Public | Register consumer/seller |
| POST | `/auth/verify-email` | Public | Verify email token |
| GET | `/auth/google/login` | Public | Start Google OAuth |
| GET | `/auth/google/callback` | Public | OAuth callback |
| POST | `/auth/token` | Public | Login |
| POST | `/auth/refresh` | Public | Refresh tokens |
| POST | `/auth/logout` | Bearer | Logout |
| POST | `/auth/forgot-password` | Public | Send reset OTP |
| POST | `/auth/reset-password` | Public | Reset with OTP |

### Consumer (requires consumer/admin)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/products` | List products (public) |
| GET | `/products/{id}` | Product detail (public) |
| GET | `/categories` | Categories (public) |
| POST | `/products/{id}/comments` | Add comment |
| GET/POST/PUT/DELETE | `/cart/*` | Cart CRUD |
| GET | `/orders`, `/orders/{id}` | Consumer orders |

### Checkout (requires consumer/admin)

| Method | Path | Description |
|--------|------|-------------|
| GET/POST/PUT/DELETE | `/addresses/*` | Delivery addresses |
| PUT | `/addresses/{id}/default` | Set default address |
| POST | `/checkout/summary` | Preview totals |
| POST | `/checkout/payment-intent` | Create PaymentIntent + draft order |
| POST | `/checkout/confirm-payment` | Confirm payment client-side |

### Seller (`/seller`, requires seller/admin + approved profile)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/seller/bootstrap` | Bootstrap data |
| GET | `/seller/dashboard` | Dashboard stats |
| GET/POST/PUT/PATCH/DELETE | `/seller/products/*` | Product CRUD |
| GET | `/seller/orders`, `/seller/orders/{id}` | Seller orders |
| PUT | `/seller/orders/{id}/ship` | Mark shipped |

### Admin (`/admin`, requires admin)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/admin/sellers` | List sellers by status |
| PATCH | `/admin/sellers/{id}/status` | Approve/reject seller |
| GET | `/admin/products` | Pending products |
| PATCH | `/admin/products/{id}/moderation` | Moderate product |
| POST/GET/PATCH | `/admin/categories/*` | Category CRUD |
| GET | `/admin/analytics/summary` | Platform analytics |

### Chat (requires any authenticated user)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/chat/conversations` | List conversations |
| POST | `/chat/conversations` | Start conversation |
| GET | `/chat/conversations/{id}/messages` | Message history |
| POST | `/chat/conversations/{id}/messages` | Send message |
| PUT | `/chat/conversations/{id}/read` | Mark read |
| GET | `/chat/unread-count` | Unread total |
| DELETE | `/chat/messages/{id}` | Soft delete |

### Webhooks

| Method | Path | Description |
|--------|------|-------------|
| POST | `/webhooks/stripe` | Stripe webhook handler |

### WebSocket

| Path | Description |
|------|-------------|
| `WS /ws/chat?token=<JWT>` | Real-time chat |

---

## 17. Database Models

```mermaid
erDiagram
    Users ||--o| SellerProfiles : has
    Users ||--o| Carts : has
    Users ||--o{ Orders : places
    Users ||--o{ DeliveryAddresses : has
    Users ||--o{ RefreshTokens : has
    Users ||--o{ ChatMessages : sends

    Carts ||--o{ CartItems : contains
    CartItems }o--|| Products : references

    SellerProfiles ||--o{ Products : sells
    Categories ||--o{ Products : categorizes
    Products ||--o{ ProductImages : has

    Orders ||--o{ OrderItems : contains
    Orders ||--o{ PaymentEvents : logs
    Orders }o--|| DeliveryAddresses : ships_to
    OrderItems }o--|| Products : references
    OrderItems }o--|| SellerProfiles : fulfilled_by

    ChatConversations ||--o{ ChatMessages : contains
    ChatConversations }o--|| Users : consumer
    ChatConversations }o--|| SellerProfiles : seller
    ChatConversations }o--|| Products : about
```

**Key enums:**

- `UserRole`: consumer, seller, admin
- `SellerProfileStatus`: pending, approved, rejected
- `ProductModerationStatus`: pending, approved, rejected
- `OrderStatus`: pending, to_be_shipped, shipped, delivered, cancelled
- `PaymentStatus`: pending, paid, failed, refunded
- `MessageSenderRole`: consumer, seller, admin

**Migrations:** `backend/alembic/versions/` (001 initial → 006 stripe/payment/addresses)

---

## 18. Key File Map

### Backend

| Area | Key files |
|------|-----------|
| Entry point | `app/main.py` |
| Config | `app/core/config.py`, `app/config/stripe.py` |
| Auth | `app/routers/auth.py`, `app/services/auth_service.py`, `app/dependencies/auth.py` |
| Consumer | `app/routers/consumer.py`, `app/services/cart_service.py` |
| Checkout | `app/routers/checkout.py`, `app/services/checkout_service.py` |
| Stripe | `app/services/stripe_service.py`, `app/services/payment_webhook_service.py` |
| Seller | `app/routers/seller.py`, `app/services/catalog_service.py` |
| Admin | `app/routers/admin.py`, `app/services/admin_service.py` |
| Chat REST | `app/routers/chat.py`, `app/services/chat_service.py` |
| Chat WS | `app/ws/chat.py`, `app/ws/connection_manager.py`, `app/ws/redis_pubsub.py` |
| Workers | `app/workers/celery_app.py`, `app/workers/email_tasks.py` |

### Frontend

| Area | Key files |
|------|-----------|
| Bootstrap | `src/main.tsx`, `src/App.tsx` |
| Routing | `src/routes/router.tsx`, `src/layouts/shells.tsx` |
| Auth | `src/features/auth/pages.tsx`, `src/store/auth-store.ts`, `src/lib/api/auth.ts` |
| API client | `src/lib/api/client.ts` |
| Checkout | `src/features/checkout/pages.tsx`, `components/PaymentForm.tsx` |
| Chat | `src/hooks/use-chat-websocket.ts`, `src/components/chat-provider.tsx`, `src/store/chat-store.ts` |
| Stripe | `src/lib/stripe.ts`, `src/lib/stripe-errors.ts` |

---

## 19. Debugging & Common Issues

### CORS errors in development

Use the Vite proxy — frontend requests should go to `/api/v1/...` (relative), not directly to `:8000`. Set `VITE_API_BASE_URL` empty in dev.

### Email not sending

1. Ensure Celery worker is running on queue `email`.
2. Check SMTP credentials (Gmail requires App Password, not account password).
3. In development, verification links may also print to backend console.

### Google OAuth redirect mismatch

Redirect URI in Google Console must match `{FRONTEND_URL}/api/v1/auth/google/callback` (frontend origin, not backend).

### Stripe payment stuck on pending

1. Check `stripe listen` is running and `STRIPE_WEBHOOK_SECRET` matches.
2. Order detail page calls `confirmCheckoutPayment` as fallback.
3. Check backend logs for webhook signature errors.

### Seller sees 403 on dashboard

Seller profile is likely `pending`. Admin must approve via `/admin/sellers`.

### Chat WebSocket disconnects

1. Verify `VITE_BACKEND_ORIGIN` is set for WS URL construction.
2. Vite proxy must have `ws: true` (configured in `vite.config.ts`).
3. JWT must be passed as query param: `/ws/chat?token=...`.

### Account locked after failed logins

5 failed attempts locks account for 15 minutes. Reset via DB or wait.

### FRONTEND_URL mismatch

Must match actual Vite port (5173 vs 5174). Affects CORS, email links, and OAuth redirects.

---

## Quick Reference: Actor Journey Map

| Actor | Register | Login home | Core actions |
|-------|----------|------------|--------------|
| **Consumer** | `/register/consumer` | `/app/orders` | Browse, cart, checkout, orders, chat |
| **Seller** | `/register/seller` → admin approval | `/seller` | Products, orders, ship, chat |
| **Admin** | DB seed only | `/admin/analytics` | Moderate sellers/products, categories, analytics |

---

*Last updated: May 2026 — reflects PaymentIntent flow, WebSocket chat, and three-role RBAC as implemented in the codebase.*
