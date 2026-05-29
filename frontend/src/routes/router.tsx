import { lazy, Suspense, useEffect, type ComponentType, type LazyExoticComponent, type ReactNode } from "react";
import { createBrowserRouter, useNavigate } from "react-router-dom";

import { DashboardShell, PublicShell, RequireAuth } from "@/layouts/shells";
import { Skeleton } from "@/components/ui/primitives";

function lazyPage<TModule, TComponent extends ComponentType<any>>(
  loader: () => Promise<TModule>,
  pick: (module: TModule) => TComponent,
): LazyExoticComponent<TComponent> {
  return lazy(async () => {
    const module = await loader();
    return { default: pick(module) };
  });
}

function RouteFallback() {
  return (
    <div className="space-y-6 py-4">
      <Skeleton className="h-10 w-48" />
      <Skeleton className="h-32 w-full" />
      <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-3">
        <Skeleton className="h-56 w-full" />
        <Skeleton className="h-56 w-full" />
        <Skeleton className="h-56 w-full" />
      </div>
    </div>
  );
}

function LazyRoute({ children }: { children: ReactNode }) {
  return <Suspense fallback={<RouteFallback />}>{children}</Suspense>;
}

const HomePage = lazyPage(() => import("@/features/catalog/pages"), (module) => module.HomePage);
const ProductsPage = lazyPage(() => import("@/features/catalog/pages"), (module) => module.ProductsPage);
const ProductDetailPage = lazyPage(() => import("@/features/catalog/pages"), (module) => module.ProductDetailPage);

const LoginPage = lazyPage(() => import("@/features/auth/pages"), (module) => module.LoginPage);
const ConsumerRegisterPage = lazyPage(() => import("@/features/auth/pages"), (module) => module.ConsumerRegisterPage);
const SellerRegisterPage = lazyPage(() => import("@/features/auth/pages"), (module) => module.SellerRegisterPage);
const VerifyEmailPage = lazyPage(() => import("@/features/auth/pages"), (module) => module.VerifyEmailPage);
const ForgotPasswordPage = lazyPage(() => import("@/features/auth/pages"), (module) => module.ForgotPasswordPage);
const ResetPasswordPage = lazyPage(() => import("@/features/auth/pages"), (module) => module.ResetPasswordPage);
const AuthCallbackPage = lazyPage(() => import("@/features/auth/pages"), (module) => module.AuthCallbackPage);

const CheckoutFlowPage = lazyPage(() => import("@/features/checkout/pages"), (module) => module.CheckoutFlowPage);
const OrderConfirmedPage = lazyPage(() => import("@/features/checkout/pages"), (module) => module.OrderConfirmedPage);
const CartPage = lazyPage(() => import("@/features/consumer/pages"), (module) => module.CartPage);
const OrdersPage = lazyPage(() => import("@/features/consumer/pages"), (module) => module.OrdersPage);
const OrderDetailPage = lazyPage(() => import("@/features/consumer/pages"), (module) => module.OrderDetailPage);
const ChatPage = lazyPage(() => import("@/features/chat/pages"), (module) => module.ChatPage);

const SellerDashboardPage = lazyPage(() => import("@/features/seller/pages"), (module) => module.SellerDashboardPage);
const SellerOrdersPage = lazyPage(() => import("@/features/seller/pages"), (module) => module.SellerOrdersPage);
const SellerOrderDetailPage = lazyPage(
  () => import("@/features/seller/pages"),
  (module) => module.SellerOrderDetailPage,
);
const SellerProductCreatePage = lazyPage(
  () => import("@/features/seller/pages"),
  (module) => module.SellerProductCreatePage,
);
const SellerProductEditPage = lazyPage(
  () => import("@/features/seller/pages"),
  (module) => module.SellerProductEditPage,
);
const SellerChatsPage = lazyPage(() => import("@/features/chat/pages"), (module) => module.SellerChatsPage);

const AdminAnalyticsPage = lazyPage(
  () => import("@/features/admin/pages"),
  (module) => module.AdminAnalyticsPage,
);
const AdminSellersPage = lazyPage(() => import("@/features/admin/pages"), (module) => module.AdminSellersPage);
const AdminProductsPage = lazyPage(() => import("@/features/admin/pages"), (module) => module.AdminProductsPage);
const AdminCategoriesPage = lazyPage(
  () => import("@/features/admin/pages"),
  (module) => module.AdminCategoriesPage,
);

function Redirect({ to }: { to: string }) {
  const navigate = useNavigate();

  useEffect(() => {
    navigate(to, { replace: true });
  }, [navigate, to]);

  return null;
}

function NotFoundPage() {
  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <div className="rounded-lg border border-border bg-surface p-8 text-center shadow-card">
        <h1 className="font-display text-2xl font-semibold text-text-primary">Page not found</h1>
        <p className="mt-2 text-sm text-text-secondary">
          The route you requested does not exist.
        </p>
      </div>
    </div>
  );
}

export const router = createBrowserRouter([
  {
    path: "/",
    element: <PublicShell />,
    children: [
      { index: true, element: <LazyRoute><HomePage /></LazyRoute> },
      { path: "products", element: <LazyRoute><ProductsPage /></LazyRoute> },
      { path: "products/:productId", element: <LazyRoute><ProductDetailPage /></LazyRoute> },
      { path: "login", element: <LazyRoute><LoginPage /></LazyRoute> },
      { path: "register", element: <Redirect to="/register/consumer" /> },
      { path: "register/consumer", element: <LazyRoute><ConsumerRegisterPage /></LazyRoute> },
      { path: "register/seller", element: <LazyRoute><SellerRegisterPage /></LazyRoute> },
      { path: "verify-email", element: <LazyRoute><VerifyEmailPage /></LazyRoute> },
      { path: "forgot-password", element: <LazyRoute><ForgotPasswordPage /></LazyRoute> },
      { path: "reset-password", element: <LazyRoute><ResetPasswordPage /></LazyRoute> },
      { path: "auth/callback", element: <LazyRoute><AuthCallbackPage /></LazyRoute> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
  {
    path: "/app",
    element: (
      <RequireAuth roles={["consumer", "admin"]}>
        <DashboardShell role="consumer" />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <Redirect to="/app/orders" /> },
      { path: "cart", element: <LazyRoute><CartPage /></LazyRoute> },
      { path: "checkout", element: <LazyRoute><CheckoutFlowPage /></LazyRoute> },
      { path: "order-confirmed/:orderId", element: <LazyRoute><OrderConfirmedPage /></LazyRoute> },
      { path: "orders", element: <LazyRoute><OrdersPage /></LazyRoute> },
      { path: "orders/:orderId", element: <LazyRoute><OrderDetailPage /></LazyRoute> },
      { path: "chat", element: <LazyRoute><ChatPage /></LazyRoute> },
    ],
  },
  {
    path: "/seller",
    element: (
      <RequireAuth roles={["seller", "admin"]}>
        <DashboardShell role="seller" />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <LazyRoute><SellerDashboardPage /></LazyRoute> },
      { path: "orders", element: <LazyRoute><SellerOrdersPage /></LazyRoute> },
      { path: "orders/:orderId", element: <LazyRoute><SellerOrderDetailPage /></LazyRoute> },
      { path: "products/new", element: <LazyRoute><SellerProductCreatePage /></LazyRoute> },
      { path: "products/:productId/edit", element: <LazyRoute><SellerProductEditPage /></LazyRoute> },
      { path: "chats", element: <LazyRoute><SellerChatsPage /></LazyRoute> },
    ],
  },
  {
    path: "/admin",
    element: (
      <RequireAuth roles={["admin"]}>
        <DashboardShell role="admin" />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <Redirect to="/admin/analytics" /> },
      { path: "analytics", element: <LazyRoute><AdminAnalyticsPage /></LazyRoute> },
      { path: "sellers", element: <LazyRoute><AdminSellersPage /></LazyRoute> },
      { path: "products", element: <LazyRoute><AdminProductsPage /></LazyRoute> },
      { path: "categories", element: <LazyRoute><AdminCategoriesPage /></LazyRoute> },
    ],
  },
]);
