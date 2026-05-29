import { useEffect, useMemo, type ComponentType, type ReactElement, type ReactNode } from "react";
import {
  BarChart3,
  Boxes,
  LayoutDashboard,
  LogOut,
  MessagesSquare,
  Minus,
  Package,
  Plus,
  ShieldCheck,
  ShoppingBag,
  ShoppingCart,
  Trash2,
  UserRoundCog,
} from "lucide-react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import toast from "react-hot-toast";

import { logoutUser } from "@/lib/api/auth";
import { getCart } from "@/lib/api/consumer";
import { clearAdminCache } from "@/lib/admin-data-cache";
import {
  prefetchAdminCategories,
  prefetchAdminEssentials,
  prefetchAdminProducts,
  prefetchAdminSellers,
} from "@/lib/admin-prefetch";
import { removeCartItemOptimistic, updateCartQuantityOptimistic } from "@/lib/cart-sync";
import { clearConsumerCache } from "@/lib/consumer-data-cache";
import { preloadConsumerHome } from "@/lib/consumer-prefetch";
import { clearSellerCache } from "@/lib/seller-data-cache";
import {
  prefetchSellerCategories,
  prefetchSellerDashboard,
  prefetchSellerOrders,
  prefetchSellerProducts,
  preloadSellerHome,
} from "@/lib/seller-prefetch";
import { cn, formatCurrency } from "@/lib/utils";
import { useAuthStore, roleHome } from "@/store/auth-store";
import { UnreadChatBadge } from "@/features/chat/components";
import { clearChatCache } from "@/lib/chat-data-cache";
import { useCartStore } from "@/store/cart-store";
import { useChatStore } from "@/store/chat-store";
import { useUiStore } from "@/store/ui-store";
import type { UserRole } from "@/types/api";
import { Button, Drawer } from "@/components/ui/primitives";

const navConfig: Record<
  UserRole,
  Array<{ to: string; label: string; icon: ComponentType<{ className?: string }> }>
> = {
  consumer: [
    { to: "/app/orders", label: "Orders", icon: Package },
    { to: "/app/chat", label: "Messages", icon: MessagesSquare },
    { to: "/app/cart", label: "Cart", icon: ShoppingCart },
  ],
  seller: [
    { to: "/seller", label: "Overview", icon: LayoutDashboard },
    { to: "/seller/chats", label: "Chats", icon: MessagesSquare },
    { to: "/seller/orders", label: "Orders", icon: ShoppingBag },
    { to: "/seller/products/new", label: "New Product", icon: Boxes },
  ],
  admin: [
    { to: "/admin/analytics", label: "Analytics", icon: BarChart3 },
    { to: "/admin/sellers", label: "Sellers", icon: UserRoundCog },
    { to: "/admin/products", label: "Products", icon: Package },
    { to: "/admin/categories", label: "Categories", icon: ShieldCheck },
  ],
};

export function ThemeController() {
  return null;
}

function CartDrawerContent() {
  const cart = useCartStore((state) => state.cart);
  const closeCartDrawer = useUiStore((state) => state.closeCartDrawer);
  const navigate = useNavigate();

  useEffect(() => {
    async function load() {
      try {
        const data = await getCart();
        useCartStore.getState().setCart(data);
      } catch {
        // Cart may not exist for non-logged-in users
      }
    }
    load();
  }, []);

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

  if (!cart?.items.length) {
    return (
      <div className="flex flex-col items-center justify-center gap-4 py-16 text-center">
        <ShoppingCart className="h-12 w-12 text-text-muted" />
        <p className="text-text-secondary">Your cart is empty</p>
        <Button
          variant="secondary"
          onClick={() => {
            closeCartDrawer();
            navigate("/products");
          }}
        >
          Browse products
        </Button>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex-1 space-y-4">
        {cart.items.map((item) => (
          <div
            key={item.product_id}
            className="flex gap-4 rounded-md border border-border bg-elevated p-3"
          >
            <div className="h-16 w-16 flex-shrink-0 overflow-hidden rounded-md bg-surface">
              {item.image_url ? (
                <img src={item.image_url} alt={item.title} className="h-full w-full object-cover" />
              ) : (
                <div className="flex h-full items-center justify-center text-xs text-text-muted">No img</div>
              )}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-text-primary">{item.title}</p>
              <p className="text-sm text-accent">{formatCurrency(item.unit_price)}</p>
              <div className="mt-2 flex items-center gap-2">
                <button
                  onClick={() => changeQuantity(item.product_id, Math.max(1, item.quantity - 1))}
                  className="rounded-sm border border-border p-1 text-text-muted hover:text-text-primary"
                >
                  <Minus className="h-3 w-3" />
                </button>
                <span className="min-w-6 text-center text-sm text-text-primary">{item.quantity}</span>
                <button
                  onClick={() => changeQuantity(item.product_id, Math.min(item.available_quantity, item.quantity + 1))}
                  className="rounded-sm border border-border p-1 text-text-muted hover:text-text-primary"
                >
                  <Plus className="h-3 w-3" />
                </button>
                <button
                  onClick={() => handleRemove(item.product_id)}
                  className="ml-auto rounded-sm p-1 text-text-muted hover:text-destructive"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="mt-6 space-y-4 border-t border-border pt-4">
        <div className="flex items-center justify-between">
          <span className="text-sm text-text-secondary">Subtotal ({cart.total_items} items)</span>
          <span className="text-lg font-semibold text-accent">{formatCurrency(cart.subtotal)}</span>
        </div>
        <Button
          className="w-full"
          onClick={() => {
            closeCartDrawer();
            navigate("/app/cart");
          }}
        >
          View Cart & Checkout
        </Button>
      </div>
    </div>
  );
}

export function PublicShell() {
  const cartCount = useCartStore((state) => state.cart?.total_items ?? 0);
  const role = useAuthStore((state) => state.role);
  const hydrated = useAuthStore((state) => state.hydrated);
  const cartDrawerOpen = useUiStore((state) => state.cartDrawerOpen);
  const openCartDrawer = useUiStore((state) => state.openCartDrawer);
  const closeCartDrawer = useUiStore((state) => state.closeCartDrawer);
  const navigate = useNavigate();

  useEffect(() => {
    if (hydrated && role === "seller") {
      navigate("/seller", { replace: true });
    }
  }, [hydrated, role, navigate]);

  const showConsumerChrome = role === "consumer" || role === "admin" || role === null;

  return (
    <div className="min-h-screen bg-base">
      <header className="sticky top-0 z-40 border-b border-border bg-base/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-2">
            <span className="font-display text-2xl font-bold text-accent">BuyKaro</span>
          </Link>

          <nav className="hidden items-center gap-1 md:flex">
            <HeaderLink to="/">Home</HeaderLink>
          </nav>

          <div className="flex items-center gap-3">
            {showConsumerChrome && role ? (
              <button
                onClick={openCartDrawer}
                className="relative rounded-md p-2 text-text-secondary transition hover:bg-surface hover:text-text-primary"
                aria-label="Open cart"
              >
                <ShoppingCart className="h-5 w-5" />
                {cartCount > 0 ? (
                  <span className="absolute -right-1 -top-1 flex h-5 w-5 items-center justify-center rounded-full bg-accent text-[10px] font-bold text-base">
                    {cartCount}
                  </span>
                ) : null}
              </button>
            ) : null}
            {!role ? (
              <Link
                to="/login"
                className="rounded-md bg-accent px-4 py-2 text-sm font-semibold text-base transition hover:bg-accent-hover"
              >
                Sign in
              </Link>
            ) : (
              <Link
                to={roleHome(role)}
                className="rounded-md border border-border px-4 py-2 text-sm font-medium text-text-secondary transition hover:bg-surface hover:text-text-primary"
              >
                Dashboard
              </Link>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
        <Outlet />
      </main>

      <footer className="border-t border-border bg-surface">
        <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
          <div className="flex flex-col items-center justify-between gap-4 md:flex-row">
            <div>
              <span className="font-display text-lg font-bold text-accent">BuyKaro</span>
              <p className="mt-1 text-sm text-text-muted">A curated marketplace experience.</p>
            </div>
            <p className="text-sm text-text-muted">&copy; {new Date().getFullYear()} BuyKaro. All rights reserved.</p>
          </div>
        </div>
      </footer>

      <Drawer open={showConsumerChrome && cartDrawerOpen} onClose={closeCartDrawer} title="Your Cart">
        <CartDrawerContent />
      </Drawer>
    </div>
  );
}

function HeaderLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        cn(
          "rounded-md px-3 py-2 text-sm font-medium transition",
          isActive
            ? "text-accent"
            : "text-text-secondary hover:text-text-primary",
        )
      }
    >
      {children}
    </NavLink>
  );
}

function adminPrefetchForPath(path: string) {
  if (path.startsWith("/admin/sellers")) {
    void prefetchAdminSellers("");
  } else if (path.startsWith("/admin/products")) {
    void prefetchAdminProducts();
  } else if (path.startsWith("/admin/categories")) {
    void prefetchAdminCategories();
  } else if (path.startsWith("/admin/analytics")) {
    void prefetchAdminEssentials();
  }
}

function sellerPrefetchForPath(path: string, userId: string | null) {
  if (!userId) return;
  if (path === "/seller") {
    void prefetchSellerDashboard(userId);
    void prefetchSellerProducts(userId);
  } else if (path.startsWith("/seller/orders")) {
    void prefetchSellerOrders(userId);
  } else if (path.startsWith("/seller/products/new")) {
    void prefetchSellerCategories();
  }
}

export function DashboardShell({ role }: { role: UserRole }) {
  const navigate = useNavigate();
  const location = useLocation();
  const clearSession = useAuthStore((state) => state.clearSession);
  const refreshToken = useAuthStore((state) => state.refreshToken);
  const userId = useAuthStore((state) => state.userId);
  const links = useMemo(() => navConfig[role], [role]);

  useEffect(() => {
    if (role === "admin") {
      prefetchAdminEssentials();
    } else if (role === "consumer") {
      preloadConsumerHome();
    } else if (role === "seller") {
      preloadSellerHome();
    }
  }, [role]);

  async function handleLogout() {
    try {
      if (refreshToken) {
        await logoutUser(refreshToken);
      }
    } catch {
      // Clear local auth regardless
    } finally {
      if (role === "admin") {
        clearAdminCache();
      }
      clearSellerCache();
      clearConsumerCache();
      clearChatCache();
      useChatStore.getState().reset();
      useCartStore.getState().clearCart();
      clearSession();
      navigate("/login");
      toast.success("You have been signed out.");
    }
  }

  return (
    <div className="min-h-screen bg-base">
      <div className="flex min-h-screen">
        <aside className="hidden w-60 flex-shrink-0 border-r border-border bg-surface lg:block">
          <div className="flex h-full flex-col p-5">
            <Link to={roleHome(role)} className="mb-8">
              <span className="font-display text-xl font-bold text-accent">BuyKaro</span>
              <p className="mt-1 text-xs font-medium uppercase tracking-widest text-text-muted">{role} panel</p>
            </Link>

            <nav className="flex-1 space-y-1">
              {links.map((item) => {
                const Icon = item.icon;
                const active = location.pathname === item.to || location.pathname.startsWith(`${item.to}/`);
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    onMouseEnter={
                      role === "admin"
                        ? () => adminPrefetchForPath(item.to)
                        : role === "seller"
                          ? () => sellerPrefetchForPath(item.to, userId)
                          : undefined
                    }
                    className={cn(
                      "flex items-center gap-3 rounded-md px-3 py-2.5 text-sm font-medium transition",
                      active
                        ? "bg-accent-muted text-accent"
                        : "text-text-secondary hover:bg-elevated hover:text-text-primary",
                    )}
                  >
                    <Icon className="h-4 w-4" />
                    <span className="flex flex-1 items-center justify-between gap-2">
                      {item.label}
                      {item.to.includes("chat") ? <UnreadChatBadge /> : null}
                    </span>
                  </NavLink>
                );
              })}
            </nav>

            <div className="space-y-2 border-t border-border pt-4">
              {role !== "seller" ? (
                <Link
                  to="/"
                  className="flex items-center gap-3 rounded-md px-3 py-2.5 text-sm font-medium text-text-secondary transition hover:bg-elevated hover:text-text-primary"
                >
                  <ShoppingBag className="h-4 w-4" />
                  Storefront
                </Link>
              ) : null}
              <button
                onClick={handleLogout}
                className="flex w-full items-center gap-3 rounded-md px-3 py-2.5 text-sm font-medium text-text-secondary transition hover:bg-elevated hover:text-destructive"
              >
                <LogOut className="h-4 w-4" />
                Sign out
              </button>
            </div>
          </div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 border-b border-border bg-base/95 backdrop-blur">
            <div className="flex items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:px-8">
              <div className="flex items-center gap-3 lg:hidden">
                <Link to={roleHome(role)} className="font-display text-lg font-bold text-accent">
                  BuyKaro
                </Link>
              </div>
              <div className="hidden lg:block" />
              <div className="flex items-center gap-2">
                <Button variant="ghost" onClick={handleLogout}>
                  <LogOut className="h-4 w-4" />
                  <span className="hidden sm:inline">Sign out</span>
                </Button>
              </div>
            </div>
          </header>
          <main className="flex-1 px-4 py-8 sm:px-6 lg:px-8">
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  );
}

export function RequireAuth({
  roles,
  children,
}: {
  roles?: UserRole[];
  children: ReactElement;
}) {
  const hydrated = useAuthStore((state) => state.hydrated);
  const accessToken = useAuthStore((state) => state.accessToken);
  const role = useAuthStore((state) => state.role);

  if (!hydrated) {
    return (
      <div className="flex min-h-[50vh] items-center justify-center">
        <div className="rounded-md border border-border bg-surface px-6 py-4 shadow-card">
          <p className="text-sm text-text-secondary">Restoring your session...</p>
        </div>
      </div>
    );
  }

  if (!accessToken || !role) {
    return <NavigateTo to="/login" />;
  }

  if (roles && !roles.includes(role)) {
    return <NavigateTo to={roleHome(role)} />;
  }

  return children;
}

function NavigateTo({ to }: { to: string }) {
  const navigate = useNavigate();

  useEffect(() => {
    navigate(to, { replace: true });
  }, [navigate, to]);

  return null;
}
