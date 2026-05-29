import { useCallback, useEffect, useRef, useState } from "react";
import { Search, ShoppingCart, Sparkles } from "lucide-react";
import toast from "react-hot-toast";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";

import { getProduct, listProducts, listPublicCategories } from "@/lib/api/consumer";
import {
  CONSUMER_STALE_MS,
  consumerCacheKeys,
} from "@/lib/consumer-data-cache";
import { addCartItemOptimistic, productToCartSnapshot } from "@/lib/cart-sync";
import { prefetchProductDetail } from "@/lib/consumer-prefetch";
import { useConsumerQuery } from "@/hooks/use-consumer-query";
import { cn, formatCurrency } from "@/lib/utils";
import { stableRequestKey } from "@/lib/api/dedupe";
import { SignInForm } from "@/features/auth/pages";
import { useAuthStore } from "@/store/auth-store";
import { useUiStore } from "@/store/ui-store";
import type { Category, Product, ProductQueryResponse } from "@/types/api";
import { ProductChatButton } from "@/features/chat/components";
import {
  AnimatedPage,
  Badge,
  Button,
  EmptyState,
  SectionHeading,
  Skeleton,
} from "@/components/ui/primitives";

function ProductCard({
  product,
  onAddToCart,
  disabled,
}: {
  product: Product;
  onAddToCart?: (product: Product) => void;
  disabled?: boolean;
}) {
  const hoverTimer = useRef<ReturnType<typeof setTimeout>>();
  const imageUrl = product.images[0]?.image_url;

  function handleMouseEnter() {
    hoverTimer.current = setTimeout(() => {
      void prefetchProductDetail(product.id);
    }, 100);
  }

  function handleMouseLeave() {
    clearTimeout(hoverTimer.current);
  }

  return (
    <div
      className="group relative overflow-hidden rounded-lg border border-border bg-surface transition hover:border-accent/30 hover:shadow-card"
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
    >
      <Link to={`/products/${product.id}`} className="block">
        <div className="aspect-[4/3] overflow-hidden bg-elevated">
          {imageUrl ? (
            <img
              src={imageUrl}
              alt={product.images[0]?.alt_text ?? product.title}
              className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
              loading="lazy"
            />
          ) : (
            <div className="flex h-full items-center justify-center text-sm text-text-muted">No image</div>
          )}
        </div>
      </Link>

      {onAddToCart ? (
        <button
          onClick={() => onAddToCart?.(product)}
          disabled={disabled}
          className="absolute right-3 top-3 rounded-md bg-accent p-2 text-base opacity-0 shadow-card transition group-hover:opacity-100 hover:bg-accent-hover disabled:opacity-50"
          aria-label="Add to cart"
        >
          <ShoppingCart className="h-4 w-4" />
        </button>
      ) : null}

      <div className="p-4 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="gold">{product.category.name}</Badge>
          {product.quantity <= 5 && product.quantity > 0 ? (
            <Badge tone="yellow">{product.quantity} left</Badge>
          ) : null}
        </div>
        <Link to={`/products/${product.id}`}>
          <h3 className="line-clamp-2 font-body text-sm font-medium text-text-primary transition hover:text-accent">
            {product.title}
          </h3>
        </Link>
        <div className="flex items-center justify-between">
          <p className="text-lg font-semibold text-accent">{formatCurrency(product.price)}</p>
          <p className="text-xs text-text-muted">{product.seller.store_name}</p>
        </div>
      </div>
    </div>
  );
}

function GuestHomePage() {
  return (
    <AnimatedPage className="flex min-h-[60vh] items-center justify-center py-8">
      <div className="w-full max-w-md space-y-6 rounded-lg border border-border bg-surface p-8 shadow-card">
        <div className="space-y-2 text-center">
          <span className="font-display text-3xl font-bold text-accent">BuyKaro</span>
          <h1 className="font-display text-xl font-semibold text-text-primary">Sign in to continue</h1>
          <p className="text-sm text-text-secondary">
            Access your orders, cart, and seller tools in one place.
          </p>
        </div>
        <SignInForm />
        <div className="space-y-2 border-t border-border pt-4 text-center text-sm text-text-muted">
          <p>
            New here?{" "}
            <Link className="font-semibold text-accent" to="/register/consumer">Create account</Link>
          </p>
          <Link className="font-semibold text-accent" to="/forgot-password">Forgot password?</Link>
        </div>
      </div>
    </AnimatedPage>
  );
}

function StorefrontHome() {
  const navigate = useNavigate();
  const role = useAuthStore((state) => state.role);
  const openCartDrawer = useUiStore((state) => state.openCartDrawer);

  const fetchProducts = useCallback(
    () => listProducts({ limit: 8, offset: 0, randomize: true }),
    [],
  );
  const fetchCategories = useCallback(
    () => listPublicCategories().catch(() => [] as Category[]),
    [],
  );

  const { data: productsData, loading: productsLoading } = useConsumerQuery(
    consumerCacheKeys.homeProducts,
    fetchProducts,
    { staleMs: CONSUMER_STALE_MS.products },
  );
  const { data: catsData } = useConsumerQuery(
    consumerCacheKeys.categories,
    fetchCategories,
    { staleMs: CONSUMER_STALE_MS.categories },
  );

  const featured = productsData?.items ?? [];
  const categories = (catsData as Category[] | null)?.filter((c) => c.is_active) ?? [];
  const loading = productsLoading && featured.length === 0;

  async function handleAdd(product: Product) {
    if (!role) {
      navigate("/login");
      return;
    }

    const added = await addCartItemOptimistic(productToCartSnapshot(product), 1, (message) => {
      toast.error(message);
    });
    if (added) {
      toast.success("Added to cart.");
      openCartDrawer();
    }
  }

  return (
    <AnimatedPage className="space-y-16">
      <section className="relative overflow-hidden rounded-lg border border-border bg-surface">
        <div className="absolute inset-0 bg-gradient-to-br from-accent-muted via-transparent to-transparent" />
        <div className="relative px-8 py-16 md:px-12 md:py-24">
          <div className="max-w-2xl space-y-6">
            <p className="text-sm font-semibold uppercase tracking-[0.3em] text-accent">Storefront</p>
            <h1 className="font-display text-4xl font-bold leading-tight text-text-primary md:text-6xl">
              Discover products<br />that define taste.
            </h1>
            <p className="text-base leading-relaxed text-text-secondary md:text-lg">
              Browse curated goods from trusted sellers and add your favorites to cart.
            </p>
            <Button onClick={() => navigate("/products")}>
              <Sparkles className="h-4 w-4" />
              Explore Collection
            </Button>
          </div>
        </div>
      </section>

      {categories.length > 0 ? (
        <section className="space-y-4">
          <h2 className="font-display text-xl font-semibold text-text-primary">Shop by Category</h2>
          <div className="flex flex-wrap gap-2">
            {categories.map((cat) => (
              <Link
                key={cat.id}
                to={`/products?category_id=${cat.id}`}
                className="rounded-md border border-border bg-surface px-4 py-2 text-sm font-medium text-text-secondary transition hover:border-accent/40 hover:bg-accent-muted hover:text-accent"
              >
                {cat.name}
              </Link>
            ))}
          </div>
        </section>
      ) : null}

      <section className="space-y-6">
        <div className="flex items-end justify-between">
          <SectionHeading
            eyebrow="Featured"
            title="Fresh from the catalog"
            description="Hand-picked from our live inventory."
          />
          <Link to="/products" className="text-sm font-semibold text-accent hover:text-accent-hover">
            View all &rarr;
          </Link>
        </div>

        {loading ? (
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {Array.from({ length: 8 }).map((_, index) => (
              <Skeleton key={index} className="h-[320px]" />
            ))}
          </div>
        ) : featured.length ? (
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {featured.map((product) => (
              <ProductCard key={product.id} product={product} onAddToCart={handleAdd} />
            ))}
          </div>
        ) : (
          <EmptyState
            title="No products yet"
            description="Check back soon — approved inventory will appear here."
          />
        )}
      </section>
    </AnimatedPage>
  );
}

export function HomePage() {
  const navigate = useNavigate();
  const role = useAuthStore((state) => state.role);
  const hydrated = useAuthStore((state) => state.hydrated);

  useEffect(() => {
    if (hydrated && role === "seller") {
      navigate("/seller", { replace: true });
    }
  }, [hydrated, role, navigate]);

  if (!hydrated) {
    return null;
  }

  if (role === "seller") {
    return null;
  }

  if (role === "consumer" || role === "admin") {
    return <StorefrontHome />;
  }

  return <GuestHomePage />;
}

export function ProductsPage() {
  const [params, setParams] = useSearchParams();
  const role = useAuthStore((state) => state.role);
  const navigate = useNavigate();
  const openCartDrawer = useUiStore((state) => state.openCartDrawer);

  const search = params.get("search") ?? "";
  const sort_by = (params.get("sort_by") as "created_at" | "price" | "title" | null) ?? "created_at";
  const sort_order = (params.get("sort_order") as "asc" | "desc" | null) ?? "desc";
  const category_id = params.get("category_id") ?? "";

  const queryParams = { search: search || undefined, sort_by, sort_order, category_id: category_id || undefined, limit: 24, offset: 0 };
  const productsKey = consumerCacheKeys.products(stableRequestKey("listing", queryParams as Record<string, unknown>));

  const fetchProducts = useCallback(
    () => listProducts(queryParams),
    [search, sort_by, sort_order, category_id],
  );
  const fetchCategories = useCallback(
    () => listPublicCategories().catch(() => [] as Category[]),
    [],
  );

  const { data, loading: productsLoading } = useConsumerQuery<ProductQueryResponse>(
    productsKey,
    fetchProducts,
    { staleMs: CONSUMER_STALE_MS.products, deps: [search, sort_by, sort_order, category_id] },
  );
  const { data: catsData } = useConsumerQuery(
    consumerCacheKeys.categories,
    fetchCategories,
    { staleMs: CONSUMER_STALE_MS.categories },
  );

  const categories = (catsData as Category[] | null)?.filter((c) => c.is_active) ?? [];
  const loading = productsLoading && !data;

  async function handleAdd(product: Product) {
    if (!role) {
      navigate("/login");
      return;
    }
    if (role === "seller") {
      toast.error("Seller accounts cannot add to cart.");
      return;
    }

    const added = await addCartItemOptimistic(productToCartSnapshot(product), 1, (message) => {
      toast.error(message);
    });
    if (added) {
      toast.success("Added to cart.");
      openCartDrawer();
    }
  }

  return (
    <AnimatedPage className="space-y-8">
      <SectionHeading
        eyebrow="Catalog"
        title="All Products"
        description="Browse, search, and filter our curated collection."
      />

      {/* Search & Sort Bar */}
      <div className="sticky top-[73px] z-20 -mx-4 border-b border-border bg-base/95 px-4 py-4 backdrop-blur sm:-mx-6 sm:px-6 lg:-mx-8 lg:px-8">
        <div className="grid gap-4 lg:grid-cols-[1fr_auto_auto]">
          <label className="relative">
            <Search className="pointer-events-none absolute left-4 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted" />
            <input
              value={search}
              onChange={(event) => setParams((current) => updateParams(current, { search: event.target.value || null }))}
              className="w-full rounded-md border border-border bg-surface py-3 pl-11 pr-4 text-sm text-text-primary placeholder:text-text-muted focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
              placeholder="Search products..."
            />
          </label>
          <select
            value={sort_by}
            onChange={(event) => setParams((current) => updateParams(current, { sort_by: event.target.value }))}
            className="rounded-md border border-border bg-surface px-4 py-3 text-sm text-text-primary focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
          >
            <option value="created_at">Newest</option>
            <option value="price">Price</option>
            <option value="title">Title</option>
          </select>
          <select
            value={sort_order}
            onChange={(event) => setParams((current) => updateParams(current, { sort_order: event.target.value }))}
            className="rounded-md border border-border bg-surface px-4 py-3 text-sm text-text-primary focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
          >
            <option value="desc">Descending</option>
            <option value="asc">Ascending</option>
          </select>
        </div>

        {/* Category Pills */}
        {categories.length > 0 ? (
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <button
              onClick={() => setParams((current) => updateParams(current, { category_id: null }))}
              className={cn(
                "rounded-sm px-3 py-1 text-sm font-medium transition",
                !category_id
                  ? "bg-accent text-base"
                  : "bg-elevated text-text-secondary hover:text-text-primary",
              )}
            >
              All
            </button>
            {categories.map((category) => (
              <button
                key={category.id}
                onClick={() => setParams((current) => updateParams(current, { category_id: category.id }))}
                className={cn(
                  "rounded-sm px-3 py-1 text-sm font-medium transition",
                  category_id === category.id
                    ? "bg-accent text-base"
                    : "bg-elevated text-text-secondary hover:text-text-primary",
                )}
              >
                {category.name}
              </button>
            ))}
          </div>
        ) : null}
      </div>

      {/* Products Grid */}
      {loading ? (
        <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {Array.from({ length: 8 }).map((_, index) => (
            <Skeleton key={index} className="h-[320px]" />
          ))}
        </div>
      ) : data?.items.length ? (
        <>
          <p className="text-sm text-text-muted">
            Showing {data.items.length} of {data.total} products
          </p>
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {data.items.map((product) => (
              <ProductCard key={product.id} product={product} onAddToCart={handleAdd} />
            ))}
          </div>
        </>
      ) : (
        <EmptyState
          title="No products found"
          description="Try adjusting your search or filters."
        />
      )}
    </AnimatedPage>
  );
}

export function ProductDetailPage() {
  const { productId = "" } = useParams();
  const [quantity, setQuantity] = useState(1);
  const [selectedImage, setSelectedImage] = useState(0);
  const navigate = useNavigate();
  const role = useAuthStore((state) => state.role);
  const openCartDrawer = useUiStore((state) => state.openCartDrawer);

  const fetchProduct = useCallback(() => getProduct(productId), [productId]);
  const { data: product, loading } = useConsumerQuery<Product>(
    consumerCacheKeys.productDetail(productId),
    fetchProduct,
    { staleMs: CONSUMER_STALE_MS.productDetail, deps: [productId] },
  );

  async function handleAdd() {
    if (!product) return;
    if (!role) {
      navigate("/login");
      return;
    }
    if (role === "seller") {
      toast.error("Seller accounts cannot add to cart.");
      return;
    }

    const added = await addCartItemOptimistic(productToCartSnapshot(product), quantity, (message) => {
      toast.error(message);
    });
    if (added) {
      toast.success("Product added to cart.");
      openCartDrawer();
    }
  }

  if (loading) {
    return (
      <AnimatedPage className="grid gap-8 lg:grid-cols-2">
        <Skeleton className="aspect-square" />
        <div className="space-y-4">
          <Skeleton className="h-8 w-3/4" />
          <Skeleton className="h-6 w-1/2" />
          <Skeleton className="h-32 w-full" />
        </div>
      </AnimatedPage>
    );
  }

  if (!product) {
    return (
      <EmptyState
        title="Product unavailable"
        description="This product may have been removed or is currently not visible."
      />
    );
  }

  const currentImage = product.images[selectedImage] ?? product.images[0];

  return (
    <AnimatedPage className="grid gap-8 lg:grid-cols-[1.1fr_0.9fr]">
      {/* Image Gallery */}
      <div className="space-y-4">
        <div className="aspect-square overflow-hidden rounded-lg border border-border bg-elevated">
          {currentImage?.image_url ? (
            <img
              src={currentImage.image_url}
              alt={currentImage.alt_text ?? product.title}
              className="h-full w-full object-cover"
            />
          ) : (
            <div className="flex h-full items-center justify-center text-text-muted">No image available</div>
          )}
        </div>
        {product.images.length > 1 ? (
          <div className="grid grid-cols-4 gap-3">
            {product.images.map((image, index) => (
              <button
                key={image.id}
                onClick={() => setSelectedImage(index)}
                className={cn(
                  "aspect-square overflow-hidden rounded-md border transition",
                  index === selectedImage ? "border-accent" : "border-border hover:border-text-muted",
                )}
              >
                <img src={image.image_url} alt={image.alt_text ?? product.title} className="h-full w-full object-cover" />
              </button>
            ))}
          </div>
        ) : null}
      </div>

      {/* Product Info */}
      <div className="space-y-6">
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2">
            <Badge tone="gold">{product.category.name}</Badge>
            <Badge tone={product.quantity > 0 ? "green" : "red"}>
              {product.quantity > 0 ? "In Stock" : "Out of Stock"}
            </Badge>
          </div>
          <h1 className="font-display text-3xl font-bold text-text-primary lg:text-4xl">{product.title}</h1>
          <p className="text-3xl font-semibold text-accent">{formatCurrency(product.price)}</p>
        </div>

        <div className="border-t border-border pt-6">
          <p className="text-sm leading-7 text-text-secondary">{product.description}</p>
        </div>

        <div className="rounded-md border border-border bg-elevated p-4">
          <p className="text-sm text-text-muted">Sold by</p>
          <p className="mt-1 font-medium text-text-primary">{product.seller.store_name}</p>
        </div>

        <div className="flex items-center gap-4">
          <div className="space-y-2">
            <span className="text-sm font-medium text-text-secondary">Quantity</span>
            <div className="flex items-center rounded-md border border-border">
              <button
                onClick={() => setQuantity(Math.max(1, quantity - 1))}
                className="px-3 py-2 text-text-muted hover:text-text-primary"
              >
                -
              </button>
              <span className="min-w-10 text-center text-sm font-semibold text-text-primary">{quantity}</span>
              <button
                onClick={() => setQuantity(Math.min(product.quantity, quantity + 1))}
                className="px-3 py-2 text-text-muted hover:text-text-primary"
              >
                +
              </button>
            </div>
          </div>
          <p className="self-end text-sm text-text-muted">{product.quantity} available</p>
        </div>

        <div className="space-y-3">
          <Button className="w-full py-3 text-base" onClick={handleAdd} disabled={product.quantity < 1}>
            <ShoppingCart className="h-5 w-5" />
            Add to Cart
          </Button>
          <ProductChatButton product={product} />
        </div>
      </div>
    </AnimatedPage>
  );
}

function updateParams(current: URLSearchParams, entries: Record<string, string | null>) {
  const next = new URLSearchParams(current);
  Object.entries(entries).forEach(([key, value]) => {
    if (!value) {
      next.delete(key);
    } else {
      next.set(key, value);
    }
  });
  return next;
}
