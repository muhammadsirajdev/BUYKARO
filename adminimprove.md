# BuyKaro Admin Performance: Problem, Solution & How Redis Caching Works

This document explains why admin pages felt slow before, what we changed, and exactly how the Redis-backed cache behaves—including login, logout, cache hits/misses, and invalidation.

---

## Executive summary

**Before:** Every admin page load ran full PostgreSQL queries (joins, full-table lists, aggregate analytics). With a small DB connection pool (`pool_size=2`), requests often waited for a connection. Latency was commonly **hundreds of milliseconds to seconds**.

**After:** Read-heavy admin endpoints store **serialized JSON responses** in **Redis** with short TTLs. Repeat reads within the TTL are served from memory (Redis) in **milliseconds**, without hitting Postgres.

**Important:** Admin response cache is **shared across all admins** and is **not tied to login sessions**. Login/logout does **not** clear or warm this cache.

---

## Table of contents

1. [What was wrong before](#1-what-was-wrong-before)
2. [Why that caused latency](#2-why-that-caused-latency)
3. [What we implemented](#3-what-we-implemented)
4. [Files involved](#4-files-involved)
5. [Cache keys, TTLs, and configuration](#5-cache-keys-ttls-and-configuration)
6. [Cache hit vs cache miss](#6-cache-hit-vs-cache-miss)
7. [Invalidation (when cache is cleared)](#7-invalidation-when-cache-is-cleared)
8. [Login, logout, and sessions](#8-login-logout-and-sessions)
9. [Redis: two different uses in BuyKaro](#9-redis-two-different-uses-in-buykaro)
10. [End-to-end workflow diagrams](#10-end-to-end-workflow-diagrams)
11. [Scenario walkthroughs](#11-scenario-walkthroughs)
12. [What is NOT cached](#12-what-is-not-cached)
13. [Failure and fallback behavior](#13-failure-and-fallback-behavior)
14. [How to verify caching](#14-how-to-verify-caching)
15. [Limitations and future improvements](#15-limitations-and-future-improvements)

---

## 1. What was wrong before

### 1.1 Every admin GET hit the database

Admin routes (`/api/v1/admin/*`) called service functions that **always** queried PostgreSQL:

| Endpoint | Previous behavior |
|----------|-------------------|
| `GET /admin/sellers` | `SELECT` all seller profiles + `joinedload(user)` |
| `GET /admin/products` | `SELECT` all non-deleted products + joins to category & seller |
| `GET /admin/categories` | `SELECT` all categories |
| `GET /admin/analytics/summary` | One large aggregate SQL (CTEs over users, sellers, products, orders) |

There was **no server-side response cache**. Navigating away and back to an admin page triggered the same work again.

### 1.2 Heavy queries, especially lists

- **Sellers / products:** Full lists with ORM `joinedload`—more rows and more joins = more DB time and serialization work.
- **Analytics:** Even after optimizing to a **single SQL query**, each request still:
  - Acquired a DB pool connection
  - Ran counts/aggregates across large tables
  - Returned through the network stack

### 1.3 Small database connection pool

In `backend/app/core/database.py`:

```python
pool_size=2
max_overflow=5
pool_timeout=30
```

Under concurrent traffic (admin + consumer + seller APIs), requests could **block up to 30 seconds** waiting for a free connection. That feels like “the API is slow” even when individual SQL is reasonable.

### 1.4 Per-request auth overhead (unchanged)

Every protected admin request still:

1. Decodes the JWT (local, fast)
2. Checks Redis for **token blacklist** (`blacklist:access:{hash}`)

That Redis call is for **security**, not for caching admin data. It remains on every request.

### 1.5 Frontend “dedupe” is not caching

`frontend/src/lib/api/dedupe.ts` only merges **two simultaneous** identical requests (e.g. React Strict Mode double-mount). It does **not** remember responses after navigation. Each visit to an admin page still called the backend.

---

## 2. Why that caused latency

Latency on a typical admin GET was roughly:

```
Total time ≈ Auth (JWT + Redis blacklist)
           + Wait for DB pool slot (0–30s under load)
           + PostgreSQL query + ORM hydration
           + Python serialization to JSON
           + Network (browser ↔ API ↔ DB host, e.g. Neon)
```

**Bottlenecks:**

1. **Repeated work** — Same analytics/list data recomputed on every page view.
2. **Pool contention** — Only 2 persistent DB connections; admin + other APIs compete.
3. **Remote DB** — Hosted Postgres adds network RTT on every query.
4. **Large payloads** — Full seller/product lists grow with marketplace size.

Caching does not make the **first** read faster; it makes **repeat reads** skip most of that path.

---

## 3. What we implemented

### 3.1 Pattern: cache-aside (lazy loading)

For each cached admin **read**:

1. Build a stable Redis **key** (e.g. `buykaro:admin:v1:analytics:summary`).
2. **`GET`** from Redis → if found, **return** (cache **hit**).
3. If not found (**miss**), run the existing DB logic, then **`SETEX`** JSON in Redis with a **TTL**.
4. On **writes** (moderation, category changes), **`DEL`** affected keys so the next read is fresh.

### 3.2 Cached endpoints

| Service function | HTTP route | Default TTL |
|------------------|------------|-------------|
| `get_platform_analytics` | `GET /admin/analytics/summary` | 60s |
| `list_categories` | `GET /admin/categories` | 300s (5 min) |
| `list_sellers` | `GET /admin/sellers?status=...` | 30s (per filter) |
| `list_products_for_moderation` | `GET /admin/products` | 30s |

### 3.3 Writes invalidate cache

| Action | Invalidated keys |
|--------|------------------|
| `moderate_seller` | All seller list keys + analytics |
| `moderate_product` | Products moderation list + analytics |
| `create_category` / `update_category` | Categories list only |

PATCH responses return fresh data from the DB for that one row; lists/analytics are invalidated so the next GET rebuilds cache.

---

## 4. Files involved

| File | Role |
|------|------|
| `backend/app/services/cache_service.py` | Keys, JSON encode/decode, `cache_get` / `cache_set` / `cache_delete`, invalidation helpers |
| `backend/app/services/admin_service.py` | Cache-aside around reads; invalidation after commits |
| `backend/app/services/redis_service.py` | Shared async Redis client (`get_redis`) |
| `backend/app/core/config.py` | `ADMIN_CACHE_*` settings |
| `backend/app/routers/admin.py` | Unchanged routes; caching is transparent in services |
| `backend/.env.example` | Documented env vars |

---

## 5. Cache keys, TTLs, and configuration

### 5.1 Redis key layout

All admin cache keys use prefix: **`buykaro:admin:v1:`**

| Key | Purpose |
|-----|---------|
| `buykaro:admin:v1:analytics:summary` | Platform analytics JSON |
| `buykaro:admin:v1:categories:list` | All categories |
| `buykaro:admin:v1:products:moderation` | Products for moderation |
| `buykaro:admin:v1:sellers:list:all` | Sellers, no filter |
| `buykaro:admin:v1:sellers:list:pending` | Filter: pending |
| `buykaro:admin:v1:sellers:list:approved` | Filter: approved |
| `buykaro:admin:v1:sellers:list:rejected` | Filter: rejected |

Keys are **global** (not per user). Any admin hitting the same endpoint shares one cached value.

### 5.2 Environment variables

```env
ADMIN_CACHE_ENABLED=true
ADMIN_CACHE_ANALYTICS_TTL=60
ADMIN_CACHE_CATEGORIES_TTL=300
ADMIN_CACHE_SELLERS_TTL=30
ADMIN_CACHE_PRODUCTS_TTL=30
REDIS_URL=redis://localhost:6379/0
```

Set `ADMIN_CACHE_ENABLED=false` to disable admin caching without removing code.

### 5.3 Serialized data

Values are JSON strings in Redis. Special types are encoded safely:

- `Decimal` (e.g. `gross_revenue`)
- `UUID`, `datetime`, `date`
- Python `Enum` → string value

On read, analytics `gross_revenue` is restored as `Decimal` for Pydantic responses.

---

## 6. Cache hit vs cache miss

### 6.1 Cache HIT

- Redis `GET key` returns a JSON string.
- Server parses JSON and returns to client.
- **No** PostgreSQL query for that endpoint.
- **No** extra DB pool slot for that read.
- Typical time: **~1–10 ms** (local Redis) plus auth overhead.

### 6.2 Cache MISS

- Redis `GET key` returns `nil` (key missing or expired).
- Server runs `_fetch_*` / DB logic (same as before caching).
- Server `SETEX key TTL json` in Redis.
- Returns data to client.
- Typical time: **same as pre-cache** for that request (often 50–500+ ms depending on DB/load).

### 6.3 TTL expiry (passive invalidation)

Even without admin actions, keys disappear after TTL:

- Analytics: 60 seconds
- Sellers/products lists: 30 seconds
- Categories: 300 seconds

Next request after expiry is a **miss** and repopulates the cache.

### 6.4 Diagram: read path

```mermaid
flowchart TD
    A[Admin browser: GET /admin/analytics/summary] --> B[FastAPI + require_admin]
    B --> C[JWT decode + Redis blacklist check]
    C --> D[list/get service: cache_get key]
    D --> E{Redis GET}
    E -->|HIT| F[loads_cache JSON]
    F --> G[Return 200 JSON - fast]
    E -->|MISS| H[PostgreSQL aggregate query]
    H --> I[cache_set SETEX with TTL]
    I --> G
```

---

## 7. Invalidation (when cache is cleared)

### 7.1 Active invalidation (on write)

After successful `db.commit()`:

```text
moderate_seller  → DELETE sellers:list:* + analytics:summary
moderate_product → DELETE products:moderation + analytics:summary
create/update category → DELETE categories:list
```

Implemented in `cache_service.py` as `invalidate_admin_*` helpers.

### 7.2 What invalidation does NOT do

- Does **not** flush entire Redis
- Does **not** clear token blacklist keys
- Does **not** clear Celery broker data
- Does **not** run automatically when a **consumer places an order** (analytics may be stale up to TTL unless another admin action invalidates)

### 7.3 Diagram: write path

```mermaid
sequenceDiagram
    participant Admin
    participant API
    participant PG as PostgreSQL
    participant Redis

    Admin->>API: PATCH /admin/products/{id}/moderation
    API->>PG: UPDATE product COMMIT
    API->>Redis: DEL products:moderation
    API->>Redis: DEL analytics:summary
    API-->>Admin: 200 updated product

    Admin->>API: GET /admin/products
    API->>Redis: GET products:moderation
    Note over API,Redis: MISS (deleted)
    API->>PG: SELECT products...
    API->>Redis: SETEX products:moderation TTL 30
    API-->>Admin: 200 full list
```

---

## 8. Login, logout, and sessions

### 8.1 Does cache reload on login?

**No.** Logging in does not:

- Pre-warm admin cache
- Clear admin cache
- Create per-user cache entries

First admin page load **after** login behaves like any other client:

- If key exists in Redis → **hit**
- If not → **miss** → DB → populate Redis

### 8.2 Does sign-out empty the admin cache?

**No.** Logout (`POST /auth/logout`) only:

- Adds the access token to Redis under `blacklist:access:{sha256(token)}` with TTL until token expiry

Admin keys like `buykaro:admin:v1:analytics:summary` **remain** in Redis. That is intentional:

- Cache holds **public marketplace aggregates/lists**, not secrets
- Another admin (or the same admin after re-login) can still benefit from warm cache
- Logout must not break other admins’ performance

### 8.3 Is cached data user-specific?

**No.** Keys are not scoped by `user_id`. Authorization still happens on every request (`require_admin`). Cached payloads are the same for any admin who passes auth.

### 8.4 Diagram: login vs admin cache

```mermaid
flowchart LR
    subgraph Auth Redis keys
        BL[blacklist:access:token_hash]
    end

    subgraph Admin cache keys
        A[buykaro:admin:v1:analytics:summary]
        S[buykaro:admin:v1:sellers:list:all]
        P[buykaro:admin:v1:products:moderation]
    end

    Login[POST /auth/token] --> JWT[JWT in browser]
    Logout[POST /auth/logout] --> BL

    JWT --> AdminGET[GET /admin/*]
    AdminGET --> A
    AdminGET --> S
    AdminGET --> P

    Logout -.->|does NOT delete| A
    Logout -.->|does NOT delete| S
    Logout -.->|does NOT delete| P
```

---

## 9. Redis: two different uses in BuyKaro

| Use | Key pattern | Purpose |
|-----|-------------|---------|
| **Token blacklist** | `blacklist:access:{hash}` | Revoked JWTs after logout |
| **Admin response cache** | `buykaro:admin:v1:*` | Fast repeated admin reads |
| **Celery** (if workers run) | Broker/backend on same `REDIS_URL` | Background jobs |

Same Redis **server**, different **namespaces**. Admin cache invalidation never touches blacklist keys.

---

## 10. End-to-end workflow diagrams

### 10.1 Before caching (every request)

```mermaid
sequenceDiagram
    participant Browser
    participant API
    participant Redis as Redis blacklist only
    participant Pool as DB pool size 2
    participant PG as PostgreSQL

    Browser->>API: GET /admin/analytics/summary + Bearer token
    API->>API: Decode JWT
    API->>Redis: EXISTS blacklist key
    API->>Pool: Acquire connection
    Pool->>PG: Heavy aggregate SQL
    PG-->>API: Row
    API-->>Browser: JSON 200 slow
```

### 10.2 After caching (second request within TTL)

```mermaid
sequenceDiagram
    participant Browser
    participant API
    participant Redis
    participant PG as PostgreSQL

    Browser->>API: GET /admin/analytics/summary + Bearer token
    API->>API: Decode JWT
    API->>Redis: EXISTS blacklist key
    API->>Redis: GET buykaro:admin:v1:analytics:summary
    Redis-->>API: Cached JSON HIT
    API-->>Browser: JSON 200 fast ms

    Note over PG: Skipped on HIT
```

### 10.3 Application startup

```mermaid
flowchart TD
    Start[Uvicorn starts] --> Life[lifespan in main.py]
    Life --> GR[get_redis - connect pool]
    Life --> Run[Serve requests]
    Run --> Health[GET /health pings Redis]
```

Admin cache is **not** preloaded at startup; it fills on first misses.

---

## 11. Scenario walkthroughs

### Scenario A: Admin opens Analytics twice in 30 seconds

1. **First load:** MISS → Postgres aggregate → SETEX 60s → response (~slower).
2. **Refresh within 60s:** HIT → Redis only → response (~ms).
3. **After 60s without moderation:** TTL expires → MISS again.

### Scenario B: Admin moderates a product, then opens Products list

1. PATCH → DB update → `DEL` products + analytics keys.
2. GET products → MISS → full list query → cache repopulated.
3. UI shows updated list (not stale cached list).

### Scenario C: Admin A logs out; Admin B (or A re-login) opens Analytics

1. Logout blacklists **only** that JWT.
2. Analytics key may still exist → **HIT** for next authorized admin request.
3. Expected: performance preserved; no security issue if only admins can call the route.

### Scenario D: New order placed on storefront (no admin action)

1. Order row inserted in Postgres.
2. Admin analytics cache **not** invalidated by that event.
3. Dashboard may show old `total_orders` / `gross_revenue` until:
   - TTL (60s) expires, or
   - Admin moderates seller/product (invalidates analytics), or
   - Manual Redis `DEL` / key expiry.

For a portfolio app, 60s staleness on analytics is usually acceptable.

### Scenario E: Redis is down

1. `cache_get` / `cache_set` catch exceptions, log warning, return `None` / skip set.
2. Request falls back to **database** (same as pre-cache).
3. App stays up; latency returns to previous levels.

---

## 12. What is NOT cached

- Auth endpoints (login, register, OTP, etc.)
- Consumer catalog, cart, checkout, orders (unless added later)
- Seller dashboards
- Admin **PATCH/POST** responses (single-entity writes go to DB; only list/analytics reads are cached)
- JWT validation and blacklist checks (every request)

---

## 13. Failure and fallback behavior

| Condition | Behavior |
|-----------|----------|
| `ADMIN_CACHE_ENABLED=false` | Always MISS path (DB only) |
| Redis connection error on GET | Treat as MISS, query DB |
| Redis error on SET | Response still returned; next request may MISS again |
| Redis error on DELETE | Stale cache possible until TTL expires |

---

## 14. How to verify caching

### 14.1 Health check

```powershell
curl http://localhost:8000/health
```

Expect `{"status":"ok",...}` when Redis is reachable.

### 14.2 Redis CLI

After loading admin analytics once:

```powershell
redis-cli GET "buykaro:admin:v1:analytics:summary"
redis-cli KEYS "buykaro:admin:v1:*"
redis-cli TTL "buykaro:admin:v1:analytics:summary"
```

- Key exists + TTL counting down → cache working.
- After moderation PATCH → related keys should be gone until next GET.

### 14.3 Python connectivity test

```powershell
cd backend
.\venv\Scripts\python.exe -c @"
import asyncio
from app.services.redis_service import get_redis

async def main():
    r = await get_redis()
    await r.ping()
    print('Redis OK')

asyncio.run(main())
"@
```

### 14.4 Observe latency

- First admin analytics load: slower (MISS).
- Immediate reload within TTL: much faster (HIT).
- Network tab in browser DevTools: smaller server wait time on HIT.

---

## 15. Limitations and future improvements

| Topic | Current state | Possible improvement |
|-------|---------------|----------------------|
| List endpoints | Full table in one cache blob | Server-side **pagination** + cache per page |
| Analytics staleness | Up to 60s; orders don't invalidate | Invalidate on order webhook or shorter TTL |
| Key scope | Global per deployment | OK for single-tenant admin; multi-tenant would need tenant prefix |
| Memory | Large seller/product lists in one JSON string | Pagination or field pruning |
| Frontend | No persistent client cache | React Query / SWR `staleTime` for even fewer round trips |
| Per-user cache | Not used | Usually unnecessary for admin aggregates |

---

## Quick reference: hit / miss / invalidate

| Event | Cache effect |
|-------|----------------|
| First GET after TTL or cold start | **MISS** → DB → SETEX |
| Repeat GET within TTL | **HIT** → Redis only |
| `moderate_seller` | **DEL** sellers keys + analytics |
| `moderate_product` | **DEL** products + analytics |
| `create_category` / `update_category` | **DEL** categories |
| Login | **No change** to admin cache |
| Logout | **No change** to admin cache (only token blacklist) |
| TTL expires | Passive **DEL** by Redis → next GET is **MISS** |

---

## Phase 2 improvements (client cache + prewarm)

See also the implementation added after initial Redis caching:

| Layer | What | Why |
|-------|------|-----|
| **Redis TTL** | Analytics default **180s** (was 60s) | Fewer periodic slow refreshes |
| **Backend prewarm** | `warm_platform_analytics_cache` every **90s** + on API startup | Redis analytics key rarely expires |
| **Frontend memory cache** | `admin-data-cache.ts` + `useAdminQuery` | Instant revisit within 2–5 min without API call |
| **Layout prefetch** | Analytics + categories when entering `/admin` | Warms browser + Redis without loading all lists |
| **Nav hover prefetch** | Sellers/products/categories on sidebar hover | Next page often already cached |
| **Logout** | `clearAdminCache()` | Clears browser cache only (not Redis) |

Env (optional): `ADMIN_CACHE_PREWARM_ENABLED`, `ADMIN_CACHE_PREWARM_INTERVAL`, `ADMIN_CACHE_ANALYTICS_TTL=180`.

---

## Summary

The latency improvement comes from **avoiding repeated PostgreSQL work** for the same admin read data by storing ready-to-send JSON in Redis (**cache-aside**). Hits are served in milliseconds; misses still use the database. Login and logout are unrelated to this cache except that every admin request must still pass JWT + blacklist checks. Writes and TTLs keep data fresh enough for moderation and dashboards while dramatically speeding up repeated views—the behavior you observed after enabling Redis and `ADMIN_CACHE_ENABLED=true`.

