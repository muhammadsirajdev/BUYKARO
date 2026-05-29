# Customer Panel Performance Optimization Plan

## Current State

The customer panel is experiencing poor performance with API endpoints taking 2-7 seconds to respond. Network analysis shows the products endpoint takes 7.3 seconds, orders take 4.5 seconds, cart takes 3.2 seconds, and authentication takes 5.2 seconds. The categories endpoint improves from 1.95 seconds to 27ms on second request, indicating caching works but isn't implemented elsewhere.

## Root Problems

### Problem 1: Products Endpoint Runs Two Separate Queries

The products listing function executes a COUNT query that scans the entire products table, then separately executes a LIST query that fetches just 8 products. On a cold database, these two sequential full-table scans cause the 7-second delay. The same data is being scanned twice for no reason.

**Solution:** Combine both operations into a single query using a PostgreSQL window function that returns both the paginated results AND the total count in one database round trip. This eliminates the second full table scan. Then wrap the function with Redis caching set to expire every 60 seconds, so repeat visits within that window return instantly without hitting the database at all.

### Problem 2: No Caching Strategy Anywhere

None of the customer-facing endpoints use Redis caching. Every request, even for identical data, hits the database directly. The categories endpoint demonstrates the opportunity: first request takes 1.95 seconds, but subsequent requests take only 27ms because something is caching it. This same pattern needs applying to products, cart, and orders.

**Solution:** Implement Redis caching for all read-heavy endpoints with appropriate TTL values. Products cache for 60 seconds since inventory changes occasionally. Cart cache for 30 seconds because it changes frequently. Orders cache for 120 seconds because order status doesn't change often from a customer's perspective. Categories cache for 5 minutes since they rarely change. On any write operation (adding to cart, updating profile, placing order), invalidate the relevant cache keys.

### Problem 3: Cart Service Has a Double Query Bug

When a new cart is created, the code commits the cart to the database, then immediately runs a second query to fetch the same cart with its relationships. This doubles the database work for new carts. Additionally, the cart response is recalculated from scratch on every page load with no caching.

**Solution:** Modify the cart creation to use flush instead of commit, then refresh the object to get its ID, then load relationships in a single intentional query instead of letting SQLAlchemy do it lazily. Then cache the entire cart response in Redis for 30 seconds. When a user adds, updates, or removes an item, delete that cache key so the next request refreshes it.

### Problem 4: Orders Endpoint Has No Pagination

The orders endpoint loads every single order a user has ever placed, all at once. As users accumulate orders over time, this gets progressively slower. The serialization then processes all those orders and their items before returning.

**Solution:** Add pagination with a default limit of 10 orders per page. Return the total count along with the paginated results so the frontend knows how many pages exist. Cache the paginated results separately by page number. When an order status changes, invalidate all cache keys for that user's orders.

### Problem 5: Missing Database Indexes

None of the commonly filtered columns have indexes. Every query that filters by status, category, user ID, or creation date performs a full table scan. On a table with thousands of products, this is acceptable. On tables that will grow to tens of thousands or more, this becomes impossible.

**Solution:** Create indexes on the most common query patterns. For products, index on the combination of is_deleted, is_active, moderation_status, and created_at in descending order since that's the default sort. For orders, index on consumer_id with created_at descending. For cart, index on cart_id with product_id. For authentication, index on user ID with is_active. These indexes will make filtered queries run in milliseconds instead of seconds.

### Problem 6: Authentication Token Validation Hits Database Every Time

Every API request validates the user's token by querying the database for the user record. On a cold database, this contributes significantly to the 5-second auth time shown in the network trace.

**Solution:** Cache authenticated user sessions in Redis for 5 minutes after successful validation. The cached data should include user ID and role. On logout, delete the cache key. This eliminates database hits for authenticated requests during an active session.

### Problem 7: Frontend Makes Fresh Requests on Every Navigation

When a user switches between product listings, cart, and orders pages, the React frontend makes new API calls every time. Even when the user returns to a page they just visited, the data is refetched. The browser cache is not being utilized.

**Solution:** Implement a stale-while-revalidate caching pattern in the frontend. Store API responses in browser memory with TTL values matching the backend Redis cache. When a component mounts, show cached data immediately if available, then refresh in the background. This makes tab switching feel instant. Additionally, implement prefetching on hover for product cards so the detail page loads before the user clicks.

## Implementation Order

**Week 1 - Critical fixes:** Add database indexes first since they require no code changes but provide immediate improvement. Then fix the products endpoint with the combined query and Redis caching. These two changes alone will bring products from 7 seconds to under 300ms.

**Week 2 - Cart and orders:** Fix the cart double query bug and add cart caching. Add pagination to orders and cache the paginated responses. These changes will bring cart from 3 seconds to under 100ms and orders from 4.5 seconds to under 200ms.

**Week 3 - Auth and frontend:** Add session caching for authentication tokens. Implement frontend stale-while-revalidate caching and prefetching. This will make the entire application feel instant after the first load.

## Expected Results

After implementing all fixes, the customer panel should see products load in under 300ms on first visit and under 10ms on repeat visits. Cart should load in under 100ms. Orders should load in under 200ms. Authentication should add under 200ms to request time. Tab switching should feel instant due to frontend caching. The database should handle 10x the current traffic without breaking a sweat.

## Rollback Plan

If any change causes issues, disable caching temporarily by setting CUSTOMER_CACHE_ENABLED=false in environment variables. The original functions remain unchanged, so reverting to the uncached version is just a config change. Database indexes can be removed if they cause issues, but they only help performance and never hurt correctness.

## Success Metrics

The optimization is successful when the products endpoint consistently responds in under 300ms, the cart in under 100ms, orders in under 200ms, and the frontend feels instant when switching between tabs. Cache hit ratio should exceed 80% for products and 70% for cart. No endpoint should ever exceed 1 second under normal traffic conditions.