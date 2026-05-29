# Frontend Specification — E-Commerce Platform

> **Audience:** AI coding agent  
> **Stack:** React 18 + TypeScript + Vite + TailwindCSS + React Query + Zustand + React Router v6  
> **API Base:** `http://localhost:8000/api/v1`  
> **Design Direction:** Refined luxury-editorial — think Net-a-Porter meets Arc.com. Dark neutral base (`#0f0f0f`), warm off-white text (`#f5f0eb`), a single electric accent (`#e8c547` — warm gold). Serif display headings (Playfair Display), clean sans-serif body (DM Sans). Smooth, purposeful motion. Every screen should feel curated and intentional.

---

## 1. Project Structure

```
src/
├── api/                  # All API calls, one file per domain
│   ├── auth.ts
│   ├── consumer.ts
│   ├── seller.ts
│   └── admin.ts
├── components/
│   ├── ui/               # Primitive reusables (Button, Input, Badge, Modal, Spinner, Toast)
│   ├── layout/           # Navbar, Footer, Sidebar, PageWrapper
│   ├── product/          # ProductCard, ProductGrid, ProductImageGallery, CommentThread
│   ├── cart/             # CartDrawer, CartItem, CartSummary
│   ├── order/            # OrderCard, OrderStatusBadge, OrderTimeline
│   └── admin/            # DataTable, ModerationCard, AnalyticsTile
├── pages/
│   ├── auth/             # Login, Register, VerifyEmail, ForgotPassword, ResetPassword
│   ├── consumer/         # Home, ProductDetail, Cart, Checkout, Orders, OrderDetail
│   ├── seller/           # Dashboard, Products, AddProduct, EditProduct, SellerOrders
│   └── admin/            # AdminDashboard, Sellers, Products, Categories, Analytics
├── store/                # Zustand slices: authStore, cartStore, uiStore
├── hooks/                # useAuth, useCart, useProducts, usePagination, useDebounce
├── lib/
│   ├── axiosClient.ts    # Axios instance + interceptors
│   ├── queryClient.ts    # React Query client config
│   └── utils.ts          # formatPrice, formatDate, truncate, cn()
├── types/                # TypeScript interfaces matching API response shapes
├── routes/               # Route definitions + guards
└── App.tsx
```

---

## 2. Design System

### 2.1 Color Tokens (CSS Variables in `index.css`)

```css
:root {
  --bg-base:        #0f0f0f;
  --bg-surface:     #1a1a1a;
  --bg-elevated:    #242424;
  --border:         #2e2e2e;
  --text-primary:   #f5f0eb;
  --text-secondary: #9e9a94;
  --text-muted:     #5c5956;
  --accent:         #e8c547;
  --accent-hover:   #f0d060;
  --accent-muted:   rgba(232, 197, 71, 0.12);
  --destructive:    #e05252;
  --success:        #4caf82;
  --info:           #5b8dee;
  --radius-sm:      4px;
  --radius-md:      8px;
  --radius-lg:      16px;
  --radius-xl:      24px;
  --shadow-card:    0 2px 16px rgba(0,0,0,0.5);
  --shadow-modal:   0 8px 48px rgba(0,0,0,0.7);
}
```

### 2.2 Typography

```css
/* In tailwind.config.ts */
fontFamily: {
  display: ['Playfair Display', 'Georgia', 'serif'],
  body:    ['DM Sans', 'system-ui', 'sans-serif'],
  mono:    ['JetBrains Mono', 'monospace'],
}
```

Import from Google Fonts: `Playfair+Display:ital,wght@0,400;0,600;0,700;1,400` and `DM+Sans:wght@300;400;500;600`.

### 2.3 Motion Principles

- Page enter: `opacity 0→1` + `translateY 12px→0`, `duration: 300ms`, `ease: cubic-bezier(0.16,1,0.3,1)`
- Card hover: subtle `translateY -3px` + box-shadow intensify, `duration: 200ms`
- Drawer/modal: slide-in from right/bottom with backdrop blur fade
- Skeleton loading on all async data (never show empty space)
- No bouncy or playful easing — keep it smooth and editorial

---

## 3. API Layer

### 3.1 Axios Client (`src/lib/axiosClient.ts`)

```ts
// Setup:
// - baseURL from env: import.meta.env.VITE_API_BASE_URL
// - Request interceptor: attach Authorization: Bearer <accessToken> from authStore
// - Response interceptor:
//     On 401 → attempt token refresh via POST /auth/refresh with stored refreshToken
//     On refresh success → retry original request with new token
//     On refresh failure → clear auth state → redirect to /login
// - Store tokens in memory (accessToken) + localStorage (refreshToken only)
```

### 3.2 React Query Setup

- `staleTime`: 60s for product feeds, 0 for cart/orders
- `retry`: 1 for most queries, 0 for auth
- Global `onError`: toast notification via uiStore
- Invalidate cart queries on any cart mutation

### 3.3 Type Definitions (`src/types/index.ts`)

Define interfaces for all response shapes:

```ts
interface User {
  id: string;
  email: string;
  username: string;
  full_name: string;
  role: 'consumer' | 'seller' | 'admin';
}

interface Product {
  id: string;
  title: string;
  description: string;
  price: number;
  quantity: number;
  is_active: boolean;
  moderation_status: 'pending' | 'approved' | 'rejected' | 'hidden';
  category: Category;
  seller: SellerSummary;
  images: ProductImage[];
  comments: Comment[];
  comment_count: number;
  created_at: string;
  updated_at: string;
}

interface ProductImage {
  id: string;
  image_url: string;
  alt_text: string;
  sort_order: number;
}

interface Comment {
  id: string;
  body: string;
  author: UserSummary;
  replies: Reply[];
  created_at: string;
}

interface Reply {
  id: string;
  body: string;
  author: UserSummary;
  created_at: string;
}

interface Category {
  id: string;
  name: string;
  is_active: boolean;
}

interface SellerSummary {
  id: string;
  username: string;
  full_name: string;
}

interface CartItem {
  product: Product;
  quantity: number;
}

interface Cart {
  items: CartItem[];
  total: number;
}

interface Order {
  id: string;
  status: string;
  items: OrderItem[];
  total: number;
  created_at: string;
}

interface PaginatedResponse<T> {
  total: number;
  items: T[];
}
```

---

## 4. Auth System

### 4.1 Zustand Auth Store (`src/store/authStore.ts`)

```ts
// State: { user: User|null, accessToken: string|null, isLoading: boolean }
// Actions:
//   login(email, password) → POST /auth/token (form-encoded)
//   register(data) → POST /auth/register
//   logout() → POST /auth/logout → clear state
//   refreshToken() → POST /auth/refresh
//   setUser(user) / setToken(token)
// Persist: refreshToken in localStorage only; accessToken in memory
```

### 4.2 Route Guards (`src/routes/`)

```ts
// <ProtectedRoute roles={['consumer','admin']} />  — redirects to /login if not authed
// <SellerRoute />                                   — redirects if not seller/admin
// <AdminRoute />                                    — redirects if not admin
// <GuestRoute />                                    — redirects authed users away from /login, /register
```

### 4.3 Auth Pages

**`/login`**
- Split layout: left = brand visual (large gold serif headline, editorial product image collage or abstract pattern), right = form
- Fields: Email, Password (with show/hide toggle)
- "Forgot password?" link → `/forgot-password`
- "Sign in with Google" button → hits `GET /auth/google/login?role=consumer`
- On success: redirect based on role (consumer→`/`, seller→`/seller/dashboard`, admin→`/admin`)

**`/register`**
- Same split layout as login
- Fields: Full Name, Username, Email, Password, Role selector (Consumer / Seller — styled as large toggle cards, not a dropdown)
- Google OAuth button with role param
- After register: show "Check your email" confirmation screen

**`/verify-email`**
- Centered minimal card
- Auto-reads `?token=` from URL query param and calls `POST /auth/verify-email`
- Shows success or error state

**`/forgot-password`**
- Single email field + submit
- Shows success state with instructions

**`/reset-password`**
- Fields: Email, OTP (6-digit input, split into individual boxes), New Password, Confirm Password

---

## 5. Consumer Pages

### 5.1 Layout

**Navbar** (fixed top, `backdrop-blur` + slight dark transparency):
- Left: Logo (wordmark in Playfair Display, gold accent)
- Center: Search bar (expands on focus with smooth animation), Category quick-links
- Right: Cart icon with item count badge, User avatar dropdown (Profile, Orders, Logout), Login/Register if guest

**Footer**: minimal — logo, brief tagline, category links, social links, copyright.

### 5.2 Home (`/`)

**API:** `GET /api/v1/products` with various query params

Layout sections (top to bottom):
1. **Hero Banner** — full-width editorial banner. Large serif headline. CTA button. Decorative product image overlapping the banner edge. No carousel — static and bold.
2. **Category Pills** — horizontal scrollable row of category filter chips. Clicking one sets `category_id` query param and filters the feed below. Load categories from `/admin/categories` (public-readable) or hardcode until admin API is confirmed accessible.
3. **Product Feed** — masonry-style or clean grid (3 cols desktop, 2 tablet, 1 mobile). Supports infinite scroll OR pagination — use `limit=20&offset=N`. Show skeleton cards while loading.
4. **Search & Sort Bar** — sticky below navbar on scroll. Includes: search input (debounced 400ms), sort dropdown (`created_at|price|title` × `asc|desc`), active filter chips.

**ProductCard component:**
- Aspect-ratio image with subtle hover zoom
- Overlay on hover: quick "Add to Cart" button
- Below image: Category badge, Title (2-line clamp), Seller name, Price (gold, bold)
- If `is_active=false` or moderation not approved → don't render (filter client-side or let backend handle)

### 5.3 Product Detail (`/products/:productId`)

**API:** `GET /api/v1/products/:productId`

Layout (two-column on desktop):

**Left column:**
- Image gallery: large primary image + thumbnail strip below. Click thumbnail = swap main image. Smooth crossfade transition.

**Right column:**
- Category breadcrumb
- Title (large, Playfair Display)
- Price (large, gold)
- Stock indicator (`quantity > 0` → "In Stock", else "Out of Stock")
- Description (with "Read more" expand if long)
- Quantity selector (−/+ stepper, min 1, max product.quantity)
- "Add to Cart" CTA (full-width, accent gold, bold)
- Seller card: avatar initial, name, "View seller's shop" link → filters home by `seller_id`

**Below fold (full width):**
- Comments section
  - Header: "Customer Reviews (N)"
  - If logged in as consumer/admin: comment form (textarea + submit)
  - Comment list: avatar initial, username, date, body text
  - Each comment: if current user is seller of this product → show "Reply" button → inline reply form
  - Render existing replies indented below parent comment

### 5.4 Cart (`/cart` or slide-out drawer)

**Recommendation:** implement as a right-side drawer (slide in from right) triggered by cart icon click. Keep `/cart` as a dedicated page too for mobile.

**API:** `GET /api/v1/cart`, `POST /api/v1/cart/items`, `PUT /api/v1/cart/items/:productId`, `DELETE /api/v1/cart/items/:productId`

Cart Drawer / Page:
- List of CartItem: image thumbnail, title, price × quantity, quantity stepper, remove button
- Order summary: subtotal, estimated note, "Proceed to Checkout" button
- Empty state: illustrated empty cart with CTA to browse

### 5.5 Checkout (`/checkout`)

**API:** `POST /api/v1/checkout/session`

- Order summary (read-only cart items list)
- Minimal form: Shipping address fields (name, address line 1, city, country — if backend supports; if not, just a "Confirm Order" screen)
- "Place Order" button → calls checkout session → on success redirect to `/orders/:orderId`
- Show loading state on submit

### 5.6 Orders (`/orders`)

**API:** `GET /api/v1/orders`

- List of order cards: Order ID (truncated), date, item count, total, status badge, "View Details" link
- Status badge colors: `pending`=muted, `processing`=info blue, `shipped`=accent gold, `delivered`=success green, `cancelled`=destructive red

### 5.7 Order Detail (`/orders/:orderId`)

**API:** `GET /api/v1/orders/:orderId`

- Order header: ID, date, total
- Status timeline (visual horizontal or vertical stepper)
- Items list: image, title, quantity, price
- Order total breakdown

---

## 6. Seller Pages

All seller pages live under `/seller/*`. Apply `<SellerRoute>` guard.

Shared **Seller Sidebar Layout** (persistent left sidebar on desktop):
- Logo
- Nav links: Dashboard, Products, Orders
- Bottom: User info + Logout

### 6.1 Seller Dashboard (`/seller/dashboard`)

- Summary stat cards: Total Products, Active Products, Total Orders, Pending Orders
- Recent orders table (last 5)
- Link to full orders page

### 6.2 Products (`/seller/products`)

**API:** Uses consumer `GET /api/v1/products?seller_id=<currentSellerId>` for listing own products.

- Searchable, sortable data table of seller's products
- Columns: Image, Title, Price, Stock, Status (active/inactive toggle using `PATCH /seller/products/:id/toggle`), Moderation status badge, Actions (Edit, Delete)
- "Add New Product" button → navigates to `/seller/products/new`
- Confirm dialog before delete (`DELETE /seller/products/:id`)

### 6.3 Add / Edit Product (`/seller/products/new`, `/seller/products/:id/edit`)

**API:** `POST /seller/products`, `PUT /seller/products/:id`

Form fields:
- Title (text input)
- Description (rich textarea)
- Price (number input, formatted)
- Quantity (number input)
- Category (select dropdown, populated from categories list)

After product is saved → navigate to image manager for that product.

**Image Manager section** (inline below form or separate tab):
- `POST /seller/products/:id/images` — upload by URL + alt text + sort order
- Display existing images in a sortable grid with delete buttons (`DELETE /seller/products/:id/images/:imageId`)

### 6.4 Seller Orders (`/seller/orders`)

**API:** `GET /seller/orders`, `GET /seller/orders/:id`, `PATCH /seller/orders/:id/status`

- Table view of all orders containing seller's products
- Order detail modal/page: items, buyer info, current status, status update dropdown + "Update" button
- Status options: `pending`, `processing`, `shipped`, `delivered`, `cancelled`

---

## 7. Admin Pages

All admin pages under `/admin/*`. Apply `<AdminRoute>` guard.

Shared **Admin Sidebar** (wider, with grouped nav):
- Platform: Dashboard, Analytics
- Moderation: Sellers, Products
- Settings: Categories

### 7.1 Admin Dashboard (`/admin`)

Redirect to `/admin/analytics`.

### 7.2 Analytics (`/admin/analytics`)

**API:** `GET /admin/analytics/summary`

- Grid of stat tiles: use actual fields from response (total users, sellers, products, orders, revenue — whatever the API returns)
- Each tile: icon, label, large number, trend indicator if available
- Keep it clean and scannable

### 7.3 Seller Moderation (`/admin/sellers`)

**API:** `GET /admin/sellers?status=pending|approved|rejected`, `PATCH /admin/sellers/:id/status`

- Tabs: All / Pending / Approved / Rejected
- Table: Seller name, email, joined date, status badge
- Row action: "Review" → opens modal with seller info + approve/reject buttons + moderation notes textarea
- On submit calls PATCH with `{ status, moderation_notes }`

### 7.4 Product Moderation (`/admin/products`)

**API:** `GET /admin/products`, `PATCH /admin/products/:id/moderation`

- Table: image thumbnail, title, seller, category, moderation status, is_active toggle
- Filter by moderation status
- Row action: opens modal → set `moderation_status` (approved/hidden/rejected) + `is_active` toggle
- Bulk action: select multiple → approve/reject all

### 7.5 Categories (`/admin/categories`)

**API:** `GET /admin/categories`, `POST /admin/categories`, `PATCH /admin/categories/:id`

- Simple list with inline edit
- Add new category: small form at top (name field + submit)
- Each row: name, active toggle, edit name inline
- No delete (only deactivate via `is_active: false`)

---

## 8. Shared Components

### 8.1 UI Primitives (`src/components/ui/`)

```
Button        — variants: primary (gold), secondary (outlined), ghost, destructive; sizes: sm/md/lg; loading spinner state
Input         — with label, error message, optional icon prefix/suffix
Textarea      — same pattern as Input
Select        — custom styled, not native
Badge         — variants: default, success, warning, error, info
Modal         — portal-based, backdrop blur, close on backdrop click or Escape
Drawer        — right/bottom slide-in, same portal pattern
Spinner       — subtle ring spinner, sized sm/md/lg
Skeleton      — rectangular + rounded variants for card loading states
Toast         — top-right stack, auto-dismiss 4s, variants: success/error/info
ConfirmDialog — wraps Modal, standardized "Are you sure?" with confirm/cancel
Pagination    — prev/next + page numbers, compact mobile variant
EmptyState    — icon + heading + subtext + optional CTA button
```

### 8.2 Layout Components

```
Navbar        — see Section 5.1
Footer        — minimal, dark
PageWrapper   — max-width container, horizontal padding, top padding below fixed navbar
SellerLayout  — sidebar + content area
AdminLayout   — wider sidebar + content area
```

### 8.3 Product Components

```
ProductCard         — see Section 5.2
ProductGrid         — responsive grid with skeleton fallback
ProductImageGallery — main image + thumbnail strip
CommentThread       — comment list + add comment form + reply forms
```

---

## 9. State Management

### 9.1 Auth Store (Zustand)

```ts
// Slice: user, accessToken, isAuthenticated
// Persist refreshToken to localStorage with zustand/middleware persist
// Actions: login, register, logout, refreshToken, hydrate (on app init)
```

### 9.2 Cart Store (Zustand)

```ts
// Sync with server on any change
// Optimistic updates: update local state immediately, rollback on API error
// Actions: addItem, updateQuantity, removeItem, clearCart, setCart
// Derived: itemCount (for navbar badge), subtotal
```

### 9.3 UI Store (Zustand)

```ts
// State: cartDrawerOpen, toasts: Toast[]
// Actions: openCartDrawer, closeCartDrawer, addToast, removeToast
```

---

## 10. Forms & Validation

Use **React Hook Form** + **Zod** for all forms.

Define Zod schemas in `src/lib/schemas.ts`:

```ts
loginSchema       — email (valid email), password (min 6)
registerSchema    — all fields + role, password confirm match
addToCartSchema   — product_id (string), quantity (min 1, integer)
productSchema     — title, description, price (positive), quantity (non-negative integer), category_id
commentSchema     — body (min 1, max 500)
resetPasswordSchema — email, otp (6 digits), new_password (min 8), confirm match
```

Show inline validation errors below each field. Use red text (`var(--destructive)`), never just border color alone.

---

## 11. Error Handling

- **Global API errors**: caught in Axios interceptor → dispatch toast via `uiStore.addToast`
- **Form errors**: React Hook Form handles field-level display
- **404 pages**: custom styled 404 with link home
- **Network offline**: show a subtle banner "You're offline"
- **Empty states**: every list/table must have a designed empty state — never just a blank div
- **Loading states**: every async operation shows skeleton or spinner — never flash of empty content

---

## 12. Environment & Configuration

```env
# .env.local
VITE_API_BASE_URL=http://localhost:8000/api/v1
VITE_GOOGLE_CLIENT_ID=<your_google_client_id>
```

---

## 13. Routing Map

```
/                           → Home (consumer feed)
/products/:productId        → Product Detail
/cart                       → Cart page (mobile fallback)
/checkout                   → Checkout
/orders                     → My Orders (consumer)
/orders/:orderId            → Order Detail (consumer)

/login                      → Login
/register                   → Register
/verify-email               → Email Verification
/forgot-password            → Forgot Password
/reset-password             → Reset Password

/seller/dashboard           → Seller Dashboard
/seller/products            → Seller Products List
/seller/products/new        → Add Product
/seller/products/:id/edit   → Edit Product
/seller/orders              → Seller Orders
/seller/orders/:id          → Seller Order Detail

/admin                      → Redirect to /admin/analytics
/admin/analytics            → Analytics
/admin/sellers              → Seller Moderation
/admin/products             → Product Moderation
/admin/categories           → Category Management

*                           → 404 Not Found
```

---

## 14. Performance Guidelines

- **Code split** all route-level components with `React.lazy` + `Suspense`
- **Images**: always set explicit `width`/`height`, use `loading="lazy"` on below-fold images
- **React Query**: use `placeholderData: keepPreviousData` on paginated queries to avoid layout shifts
- **Debounce** all search inputs (400ms)
- **Memoize** expensive list renders with `React.memo` and `useMemo` for derived data

---

## 15. Accessibility

- All interactive elements reachable by keyboard
- Focus rings visible (use `focus-visible:ring-2 ring-offset-2 ring-accent`)
- Images have `alt` text (from `ProductImage.alt_text` or fallback to product title)
- Color contrast ratio ≥ 4.5:1 for body text on backgrounds
- ARIA labels on icon-only buttons (cart, close drawer, etc.)
- Form fields have associated `<label>` elements

---

## 16. Implementation Order (Recommended)

1. **Setup**: Vite project, TailwindCSS, font imports, CSS variables, folder structure, axiosClient, queryClient
2. **Types**: All TypeScript interfaces
3. **Auth**: Store + interceptors + Login + Register pages
4. **UI Primitives**: Button, Input, Badge, Toast, Spinner, Skeleton, Modal
5. **Layout**: Navbar, Footer, PageWrapper
6. **Home page**: ProductCard + ProductGrid + feed API integration
7. **Product Detail**: Gallery + Comments
8. **Cart**: Drawer + store + mutations
9. **Checkout + Orders**: consumer flow completion
10. **Seller pages**: Layout + Products CRUD + Orders
11. **Admin pages**: Moderation tables + Analytics
12. **Polish**: Animations, empty states, error boundaries, 404

---

## 17. Key UX Decisions Summary

| Decision | Choice | Reason |
|---|---|---|
| Cart | Slide-out drawer | Non-disruptive, keeps user on page |
| Auth tokens | Memory + localStorage | Security best practice |
| Product feed | Offset pagination | API supports `limit`/`offset` |
| Image upload | URL-based | API takes `image_url`, no file upload endpoint |
| Google OAuth | Redirect to backend URL | Backend handles OAuth flow |
| Admin/Seller distinction | Role from `user.role` | Single user object with role field |
| Form library | React Hook Form + Zod | Type-safe validation |
| State | Zustand (lightweight) | Minimal boilerplate, no reducers |

---

*This document is the single source of truth for the frontend implementation. Every page, component, and API call described here maps directly to the backend endpoints listed in the API documentation. Build in the order specified in Section 16 to ensure a stable foundation before layering complexity.*