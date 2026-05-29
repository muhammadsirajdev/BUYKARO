import { useCallback, useEffect, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  Boxes,
  ImagePlus,
  PackageCheck,
  ShieldAlert,
  Store,
  Trash2,
} from "lucide-react";
import { useForm } from "react-hook-form";
import toast from "react-hot-toast";
import { Link, useNavigate, useParams } from "react-router-dom";
import { z } from "zod";

import {
  addSellerProductImage,
  createSellerProduct,
  deleteSellerProduct,
  getSellerDashboard,
  getSellerOrder,
  getSellerProduct,
  listSellerCategories,
  listSellerOrders,
  listSellerProducts,
  markSellerOrderShipped,
  toggleSellerProduct,
  updateSellerProduct,
} from "@/lib/api/seller";
import { getErrorMessage } from "@/lib/api/client";
import { formatCurrency, formatDate, sentenceCase } from "@/lib/utils";
import { useSellerQuery } from "@/hooks/use-seller-query";
import {
  SELLER_STALE_MS,
  invalidateSellerCache,
  invalidateSellerCacheByPrefix,
  sellerCacheKeys,
  setSellerCache,
} from "@/lib/seller-data-cache";
import { prefetchSellerOrderDetail, prefetchSellerProductDetail } from "@/lib/seller-prefetch";
import { useAuthStore } from "@/store/auth-store";
import type { SellerDashboard, SellerOrder, SellerProduct } from "@/types/api";
import {
  AnimatedPage,
  Badge,
  Button,
  Card,
  EmptyState,
  Input,
  SectionHeading,
  Select,
  Skeleton,
  SurfaceTable,
  TableCell,
  TableRow,
  Textarea,
} from "@/components/ui/primitives";

const productSchema = z.object({
  title: z.string().min(3, "Minimum 3 characters.").max(200),
  description: z.string().min(10, "Minimum 10 characters."),
  price: z.coerce.number().gt(0, "Price must be greater than 0."),
  quantity: z.coerce.number().int().min(0, "Cannot be negative."),
  category_id: z.string().min(1, "Select a category."),
});

const imageSchema = z.object({
  image_url: z.string().min(5, "Enter an image URL.").max(500),
  alt_text: z.string().max(255).optional().or(z.literal("")),
  sort_order: z.coerce.number({ message: "Must be a number" }).int().min(0),
});

type ProductFormInput = z.input<typeof productSchema>;
type ProductFormOutput = z.output<typeof productSchema>;

function isPendingApprovalMessage(message: string) {
  return message.toLowerCase().includes("awaiting admin approval");
}

function PendingSellerState() {
  return (
    <EmptyState
      title="Seller approval pending"
      description="Your seller profile is awaiting admin approval. You'll be able to manage products and orders once approved."
    />
  );
}

function ImageForm({
  productId,
  onCreated,
}: {
  productId: string;
  onCreated?: () => void;
}) {
  const form = useForm({
    resolver: zodResolver(imageSchema),
    defaultValues: { image_url: "", alt_text: "", sort_order: 0 },
  });

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      await addSellerProductImage(productId, {
        image_url: values.image_url,
        alt_text: values.alt_text || null,
        sort_order: values.sort_order,
      });
      toast.success("Image added.");
      form.reset({ image_url: "", alt_text: "", sort_order: 0 });
      onCreated?.();
    } catch (error) {
      toast.error(getErrorMessage(error, "Unable to add image."));
    }
  });

  return (
    <Card className="space-y-4">
      <p className="font-medium text-text-primary">Add Product Image</p>
      <form className="grid gap-4" onSubmit={onSubmit}>
        <Input label="Image URL" placeholder="https://..." error={form.formState.errors.image_url?.message} {...form.register("image_url")} />
        <Input label="Alt text" placeholder="Product description" error={form.formState.errors.alt_text?.message} {...form.register("alt_text")} />
        <Input label="Sort order" type="number" error={form.formState.errors.sort_order?.message} {...form.register("sort_order")} />
        <Button type="submit" loading={form.formState.isSubmitting}>
          <ImagePlus className="h-4 w-4" />
          Add image
        </Button>
      </form>
    </Card>
  );
}

function invalidateSellerWriteCaches(userId: string | null, orderId?: string, productId?: string) {
  if (!userId) return;
  invalidateSellerCache(sellerCacheKeys.dashboard(userId));
  invalidateSellerCacheByPrefix(`seller:products:${userId}:`);
  invalidateSellerCacheByPrefix(`seller:orders:${userId}:`);
  if (orderId) {
    invalidateSellerCache(sellerCacheKeys.orderDetail(orderId));
  }
  if (productId) {
    invalidateSellerCache(sellerCacheKeys.productDetail(userId, productId));
  }
}

function SellerShipOrderButton({
  order,
  onSaved,
}: {
  order: SellerOrder;
  onSaved: (order: SellerOrder) => void;
}) {
  const [loading, setLoading] = useState(false);

  if (order.status === "shipped" || order.status === "delivered") {
    return <p className="text-sm font-semibold text-green-400">Shipped ✓</p>;
  }

  if (order.status !== "to_be_shipped") {
    return null;
  }

  async function handleShip() {
    setLoading(true);
    try {
      const updated = await markSellerOrderShipped(order.id);
      onSaved(updated);
      const userId = useAuthStore.getState().userId;
      invalidateSellerWriteCaches(userId, order.id);
      setSellerCache(sellerCacheKeys.orderDetail(order.id), updated);
      toast.success("Order marked as shipped.");
    } catch (error) {
      toast.error(getErrorMessage(error, "Unable to mark order as shipped."));
    } finally {
      setLoading(false);
    }
  }

  return (
    <Button type="button" onClick={handleShip} loading={loading}>
      <PackageCheck className="h-4 w-4" />
      Mark as shipped
    </Button>
  );
}

export function SellerDashboardPage() {
  const [pendingApproval, setPendingApproval] = useState(false);
  const hydrated = useAuthStore((state) => state.hydrated);
  const userId = useAuthStore((state) => state.userId);

  const dashboardFetcher = useCallback(async () => getSellerDashboard(), []);
  const productsFetcher = useCallback(async () => listSellerProducts({ limit: 20, offset: 0 }), []);

  const dashboardKey = userId ? sellerCacheKeys.dashboard(userId) : "seller:dashboard:pending";
  const productsKey = userId ? sellerCacheKeys.products(userId, 1) : "seller:products:pending";

  const queryEnabled = Boolean(userId && hydrated);

  const {
    data: dashboard,
    loading: dashboardLoading,
    error: dashboardError,
  } = useSellerQuery<SellerDashboard>(dashboardKey, dashboardFetcher, {
    staleMs: SELLER_STALE_MS.dashboard,
    deps: [userId, hydrated],
    enabled: queryEnabled,
  });

  const { data: productsPage, loading: productsLoading } = useSellerQuery(
    productsKey,
    productsFetcher,
    { staleMs: SELLER_STALE_MS.products, deps: [userId, hydrated], enabled: queryEnabled },
  );

  useEffect(() => {
    if (!dashboardError) return;
    const message = getErrorMessage(dashboardError, "");
    if (isPendingApprovalMessage(message)) {
      setPendingApproval(true);
    } else if (message) {
      toast.error(message);
    }
  }, [dashboardError]);

  const loading =
    !hydrated ||
    !userId ||
    (dashboardLoading && !dashboard) ||
    (productsLoading && !productsPage);

  if (loading) {
    return (
      <AnimatedPage>
        <Skeleton className="h-[320px]" />
      </AnimatedPage>
    );
  }

  if (pendingApproval) {
    return (
      <AnimatedPage className="space-y-6">
        <SectionHeading eyebrow="Seller" title="Dashboard" description="Your seller account is pending approval." />
        <PendingSellerState />
      </AnimatedPage>
    );
  }

  if (!dashboard) {
    return (
      <AnimatedPage>
        <EmptyState title="Unable to load dashboard" description="Please try again in a moment." />
      </AnimatedPage>
    );
  }

  const products = productsPage?.items ?? [];
  const orders = dashboard.recent_orders;
  const orderCounts = dashboard.order_counts;
  const totalOrders =
    orderCounts.to_be_shipped + orderCounts.shipped + orderCounts.delivered;

  return (
    <AnimatedPage className="space-y-8">
      <SectionHeading eyebrow="Seller" title="Dashboard" description="Overview of your store performance." />

      <div className="grid gap-6 md:grid-cols-3 xl:grid-cols-6">
        <Card hover>
          <p className="text-sm text-text-muted">Total Products</p>
          <p className="mt-2 text-3xl font-semibold text-text-primary">{dashboard.total_products}</p>
        </Card>
        <Card hover>
          <p className="text-sm text-text-muted">Active Products</p>
          <p className="mt-2 text-3xl font-semibold text-text-primary">{dashboard.active_products}</p>
        </Card>
        <Card hover>
          <p className="text-sm text-text-muted">Paid Orders</p>
          <p className="mt-2 text-3xl font-semibold text-text-primary">{totalOrders}</p>
        </Card>
        <Card hover>
          <p className="text-sm text-text-muted">To Be Shipped</p>
          <p className="mt-2 text-3xl font-semibold text-text-primary">{orderCounts.to_be_shipped}</p>
        </Card>
        <Card hover>
          <p className="text-sm text-text-muted">Shipped</p>
          <p className="mt-2 text-3xl font-semibold text-text-primary">{orderCounts.shipped}</p>
        </Card>
        <Card hover>
          <p className="text-sm text-text-muted">Revenue (Paid)</p>
          <p className="mt-2 text-3xl font-semibold text-accent">{formatCurrency(dashboard.total_revenue)}</p>
        </Card>
      </div>

      {dashboard.low_stock_products.length > 0 ? (
        <div className="space-y-4">
          <h2 className="font-display text-xl font-semibold text-text-primary">Low Stock Alerts</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {dashboard.low_stock_products.map((product) => (
              <Card key={product.id} className="flex items-center justify-between gap-3">
                <div>
                  <p className="font-medium text-text-primary">{product.title}</p>
                  <p className="text-sm text-text-muted">{product.quantity} left in stock</p>
                </div>
                <Link className="text-sm font-semibold text-accent" to={`/seller/products/${product.id}/edit`}>
                  Restock
                </Link>
              </Card>
            ))}
          </div>
        </div>
      ) : null}

      {/* Products List */}
      {products.length > 0 ? (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-xl font-semibold text-text-primary">Your Products</h2>
            <Link to="/seller/products/new" className="text-sm font-semibold text-accent">
              + Add New
            </Link>
          </div>
          <SurfaceTable columns={["Product", "Price", "Stock", "Status", "Moderation", "Actions"]}>
            {products.map((product) => (
              <TableRow key={product.id}>
                <TableCell>
                  <div className="flex items-center gap-3">
                    <div className="h-10 w-10 overflow-hidden rounded-md bg-elevated">
                      {product.images[0]?.image_url ? (
                        <img src={product.images[0].image_url} alt="" className="h-full w-full object-cover" />
                      ) : null}
                    </div>
                    <span className="font-medium text-text-primary">{product.title}</span>
                  </div>
                </TableCell>
                <TableCell className="text-accent">{formatCurrency(product.price)}</TableCell>
                <TableCell>{product.quantity}</TableCell>
                <TableCell>
                  <Badge tone={product.is_active ? "green" : "red"}>
                    {product.is_active ? "Active" : "Inactive"}
                  </Badge>
                </TableCell>
                <TableCell>
                  <Badge tone={product.moderation_status === "approved" ? "green" : product.moderation_status === "rejected" ? "red" : "yellow"}>
                    {sentenceCase(product.moderation_status)}
                  </Badge>
                </TableCell>
                <TableCell>
                  <Link
                    className="text-sm font-semibold text-accent"
                    to={`/seller/products/${product.id}/edit`}
                    onMouseEnter={() => {
                      if (userId) void prefetchSellerProductDetail(userId, product.id);
                    }}
                  >
                    Edit
                  </Link>
                </TableCell>
              </TableRow>
            ))}
          </SurfaceTable>
        </div>
      ) : null}

      {/* Recent Orders */}
      {orders.length > 0 ? (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-xl font-semibold text-text-primary">Recent Paid Orders</h2>
            <Link to="/seller/orders" className="text-sm font-semibold text-accent">
              View all &rarr;
            </Link>
          </div>
          <div className="space-y-3">
            {orders.slice(0, 5).map((order) => (
              <div key={order.id} className="flex items-center justify-between rounded-lg border border-border bg-surface p-4">
                <div>
                  <p className="font-medium text-text-primary">{order.order_number}</p>
                  <p className="text-sm text-text-muted">{order.consumer_name}</p>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-sm font-medium text-text-primary">{formatCurrency(order.total_amount)}</span>
                  <Badge tone={order.status === "delivered" ? "green" : order.status === "cancelled" ? "red" : "yellow"}>
                    {sentenceCase(order.status)}
                  </Badge>
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </AnimatedPage>
  );
}

export function SellerOrdersPage() {
  const [page, setPage] = useState(1);
  const [pendingApproval, setPendingApproval] = useState(false);
  const userId = useAuthStore((state) => state.userId);
  const limit = 15;
  const days = 30;
  const offset = (page - 1) * limit;

  const ordersFetcher = useCallback(
    () => listSellerOrders({ limit, offset, days }),
    [offset],
  );

  const ordersKey = userId ? sellerCacheKeys.orders(userId, page, days) : "seller:orders:pending";

  const { data: ordersPage, loading, error } = useSellerQuery(ordersKey, ordersFetcher, {
    staleMs: SELLER_STALE_MS.orders,
    deps: [userId, page],
    enabled: Boolean(userId),
  });

  useEffect(() => {
    if (!error) return;
    const message = getErrorMessage(error, "");
    if (isPendingApprovalMessage(message)) {
      setPendingApproval(true);
    } else if (message) {
      toast.error(message);
    }
  }, [error]);

  if (loading && !ordersPage) return <AnimatedPage><Skeleton className="h-[320px]" /></AnimatedPage>;
  if (pendingApproval) return <AnimatedPage><PendingSellerState /></AnimatedPage>;

  const orders = ordersPage?.items ?? [];
  const total = ordersPage?.total ?? 0;
  const totalPages = Math.max(1, Math.ceil(total / limit));

  return (
    <AnimatedPage className="space-y-6">
      <SectionHeading
        eyebrow="Seller"
        title="Orders"
        description={`Paid orders from the last ${days} days. Failed or incomplete checkouts are not shown.`}
      />
      {orders.length ? (
        <>
          <SurfaceTable columns={["Order", "Customer", "Status", "Amount", ""]}>
            {orders.map((order) => (
              <TableRow key={order.id}>
                <TableCell>
                  <div>
                    <p className="font-medium text-text-primary">{order.order_number}</p>
                    <p className="text-xs text-text-muted">{order.items.length} items</p>
                  </div>
                </TableCell>
                <TableCell>{order.consumer_name}</TableCell>
                <TableCell>
                  <Badge tone={order.status === "delivered" ? "green" : order.status === "cancelled" ? "red" : "yellow"}>
                    {sentenceCase(order.status)}
                  </Badge>
                </TableCell>
                <TableCell className="font-medium text-text-primary">{formatCurrency(order.total_amount)}</TableCell>
                <TableCell className="text-right">
                  <Link
                    className="text-sm font-semibold text-accent"
                    to={`/seller/orders/${order.id}`}
                    onMouseEnter={() => void prefetchSellerOrderDetail(order.id)}
                  >
                    Manage
                  </Link>
                </TableCell>
              </TableRow>
            ))}
          </SurfaceTable>
          {totalPages > 1 ? (
            <div className="flex items-center justify-between">
              <p className="text-sm text-text-muted">
                Page {page} of {totalPages} ({total} orders)
              </p>
              <div className="flex gap-2">
                <Button type="button" variant="secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                  Previous
                </Button>
                <Button type="button" variant="secondary" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>
                  Next
                </Button>
              </div>
            </div>
          ) : null}
        </>
      ) : (
        <EmptyState title="No orders yet" description="Orders appear here once customers complete payment." />
      )}
    </AnimatedPage>
  );
}

export function SellerOrderDetailPage() {
  const { orderId = "" } = useParams();
  const [pendingApproval, setPendingApproval] = useState(false);

  const orderFetcher = useCallback(async () => getSellerOrder(orderId), [orderId]);
  const orderKey = sellerCacheKeys.orderDetail(orderId);

  const { data: order, loading, error, setData: setOrder } = useSellerQuery(orderKey, orderFetcher, {
    staleMs: SELLER_STALE_MS.orderDetail,
    deps: [orderId],
    enabled: Boolean(orderId),
  });

  useEffect(() => {
    if (!error) return;
    const message = getErrorMessage(error, "");
    if (isPendingApprovalMessage(message)) {
      setPendingApproval(true);
    } else if (message) {
      toast.error(message);
    }
  }, [error]);

  if (!orderId) return <EmptyState title="Order not found" description="This order could not be loaded." />;
  if (loading && !order) return <AnimatedPage><Skeleton className="h-[320px]" /></AnimatedPage>;
  if (pendingApproval) return <AnimatedPage><PendingSellerState /></AnimatedPage>;
  if (!order) return <EmptyState title="Order not found" description="This order could not be loaded." />;

  return (
    <AnimatedPage className="space-y-8">
      <SectionHeading
        eyebrow="Seller"
        title={order.order_number}
        description={`Customer: ${order.consumer_name}`}
        action={<Badge tone={order.status === "delivered" ? "green" : order.status === "cancelled" ? "red" : "yellow"}>{sentenceCase(order.status)}</Badge>}
      />
      <div className="grid gap-6 lg:grid-cols-[0.85fr_1.15fr]">
        <Card className="space-y-5">
          <div>
            <p className="text-sm text-text-muted">Total</p>
            <p className="mt-2 text-3xl font-semibold text-accent">{formatCurrency(order.total_amount)}</p>
          </div>
          <p className="text-sm text-text-muted">Payment: {sentenceCase(order.payment_status)}</p>
          {order.address ? (
            <div className="text-sm text-text-muted">
              <p className="font-medium text-text-primary">Delivery address</p>
              <p>{order.address.full_name}</p>
              <p>{order.address.address_line_1}</p>
              <p>{order.address.city}, {order.address.state}</p>
            </div>
          ) : null}
          <p className="text-sm text-text-muted">Created {formatDate(order.created_at)}</p>
          <SellerShipOrderButton order={order} onSaved={setOrder} />
        </Card>
        <div className="space-y-4">
          {order.items.map((item) => (
            <div key={item.id} className="rounded-lg border border-border bg-surface p-4">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <p className="font-medium text-text-primary">{item.product_title}</p>
                  <p className="text-sm text-text-muted">{item.quantity} x {formatCurrency(item.unit_price)}</p>
                </div>
                <Badge tone={item.status === "delivered" ? "green" : item.status === "cancelled" ? "red" : "yellow"}>
                  {sentenceCase(item.status)}
                </Badge>
              </div>
              <p className="mt-2 text-sm font-medium text-text-primary">Total: {formatCurrency(item.total_price)}</p>
            </div>
          ))}
        </div>
      </div>
    </AnimatedPage>
  );
}

export function SellerProductCreatePage() {
  const [createdProduct, setCreatedProduct] = useState<SellerProduct | null>(null);

  const categoriesFetcher = useCallback(() => listSellerCategories(), []);
  const { data: categoriesData, loading: categoriesLoading } = useSellerQuery(
    sellerCacheKeys.categories,
    categoriesFetcher,
    { staleMs: SELLER_STALE_MS.categories },
  );
  const categories = categoriesData ?? [];

  const form = useForm<ProductFormInput, undefined, ProductFormOutput>({
    resolver: zodResolver(productSchema),
    defaultValues: { title: "", description: "", price: 0, quantity: 1, category_id: "" },
  });

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const product = await createSellerProduct(values);
      setCreatedProduct(product);
      invalidateSellerWriteCaches(useAuthStore.getState().userId);
      toast.success("Product created successfully.");
    } catch (error) {
      toast.error(getErrorMessage(error, "Unable to create product."));
    }
  });

  return (
    <AnimatedPage className="space-y-8">
      <SectionHeading eyebrow="Seller" title="Create Product" description="Add a new product to your store." />

      <div className="grid gap-6 xl:grid-cols-[1fr_0.9fr]">
        <Card>
          {categoriesLoading && categories.length === 0 ? <Skeleton className="h-[320px]" /> : null}
          <form className={`grid gap-4 ${categoriesLoading && categories.length === 0 ? "hidden" : ""}`} onSubmit={onSubmit}>
            <Input label="Title" placeholder="Product name" error={form.formState.errors.title?.message} {...form.register("title")} />
            <Textarea label="Description" placeholder="Describe your product..." error={form.formState.errors.description?.message} {...form.register("description")} />
            <div className="grid gap-4 sm:grid-cols-2">
              <Input label="Price" type="number" step="0.01" error={form.formState.errors.price?.message} {...form.register("price")} />
              <Input label="Quantity" type="number" error={form.formState.errors.quantity?.message} {...form.register("quantity")} />
            </div>
            {categories.length > 0 ? (
              <Select label="Category" error={form.formState.errors.category_id?.message} {...form.register("category_id")}>
                <option value="">Select category</option>
                {categories.map((cat) => (
                  <option key={cat.id} value={cat.id}>{cat.name}</option>
                ))}
              </Select>
            ) : (
              <Input label="Category ID" placeholder="Paste category UUID" error={form.formState.errors.category_id?.message} {...form.register("category_id")} />
            )}
            <Button type="submit" loading={form.formState.isSubmitting}>
              <Boxes className="h-4 w-4" />
              Create product
            </Button>
          </form>
        </Card>

        <div className="space-y-6">
          {createdProduct ? (
            <Card className="space-y-4">
              <div className="flex items-center justify-between">
                <p className="font-medium text-text-primary">{createdProduct.title}</p>
                <Badge tone="yellow">{sentenceCase(createdProduct.moderation_status)}</Badge>
              </div>
              <p className="text-sm text-text-muted">Product created. Add images below or edit later.</p>
              <Link className="text-sm font-semibold text-accent" to={`/seller/products/${createdProduct.id}/edit`}>
                Open editor &rarr;
              </Link>
            </Card>
          ) : null}
          {createdProduct ? <ImageForm productId={createdProduct.id} /> : null}
        </div>
      </div>
    </AnimatedPage>
  );
}

export function SellerProductEditPage() {
  const { productId = "" } = useParams();
  const [updatedProduct, setUpdatedProduct] = useState<SellerProduct | null>(null);
  const userId = useAuthStore((state) => state.userId);
  const navigate = useNavigate();

  const productFetcher = useCallback(() => getSellerProduct(productId), [productId]);
  const categoriesFetcher = useCallback(() => listSellerCategories(), []);

  const productKey = userId ? sellerCacheKeys.productDetail(userId, productId) : "seller:product:pending";
  const queryEnabled = Boolean(userId && productId);

  const { data: product, loading: productLoading } = useSellerQuery(
    productKey,
    productFetcher,
    { staleMs: SELLER_STALE_MS.productDetail, deps: [productId, userId], enabled: queryEnabled },
  );

  const { data: categoriesData } = useSellerQuery(
    sellerCacheKeys.categories,
    categoriesFetcher,
    { staleMs: SELLER_STALE_MS.categories },
  );
  const categories = categoriesData ?? [];

  const form = useForm<ProductFormInput, undefined, ProductFormOutput>({
    resolver: zodResolver(productSchema),
    defaultValues: { title: "", description: "", price: 0, quantity: 0, category_id: "" },
  });

  useEffect(() => {
    if (!product) return;
    form.reset({
      title: product.title,
      description: product.description,
      price: Number(product.price),
      quantity: product.quantity,
      category_id: product.category.id,
    });
  }, [product, form]);

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const product = await updateSellerProduct(productId, values);
      setUpdatedProduct(product);
      invalidateSellerWriteCaches(useAuthStore.getState().userId, undefined, productId);
      setSellerCache(sellerCacheKeys.productDetail(useAuthStore.getState().userId!, productId), product);
      toast.success("Product updated.");
    } catch (error) {
      toast.error(getErrorMessage(error, "Unable to update product."));
    }
  });

  async function handleToggle() {
    try {
      const product = await toggleSellerProduct(productId);
      setUpdatedProduct(product);
      invalidateSellerWriteCaches(useAuthStore.getState().userId, undefined, productId);
      toast.success("Visibility toggled.");
    } catch (error) {
      toast.error(getErrorMessage(error, "Unable to toggle product."));
    }
  }

  async function handleDelete() {
    if (!confirm("Are you sure you want to delete this product?")) return;
    try {
      await deleteSellerProduct(productId);
      invalidateSellerWriteCaches(useAuthStore.getState().userId, undefined, productId);
      toast.success("Product deleted.");
      navigate("/seller");
    } catch (error) {
      toast.error(getErrorMessage(error, "Unable to delete product."));
    }
  }

  if (productLoading && !product) {
    return (
      <AnimatedPage>
        <Skeleton className="h-[320px]" />
      </AnimatedPage>
    );
  }

  return (
    <AnimatedPage className="space-y-8">
      <SectionHeading eyebrow="Seller" title="Edit Product" description="Update product details, manage images, or change visibility." />

      <div className="grid gap-6 xl:grid-cols-[1fr_0.9fr]">
        <Card>
          <form className="grid gap-4" onSubmit={onSubmit}>
            <Input label="Title" error={form.formState.errors.title?.message} {...form.register("title")} />
            <Textarea label="Description" error={form.formState.errors.description?.message} {...form.register("description")} />
            <div className="grid gap-4 sm:grid-cols-2">
              <Input type="number" step="0.01" label="Price" error={form.formState.errors.price?.message} {...form.register("price")} />
              <Input type="number" label="Quantity" error={form.formState.errors.quantity?.message} {...form.register("quantity")} />
            </div>
            {categories.length > 0 ? (
              <Select label="Category" error={form.formState.errors.category_id?.message} {...form.register("category_id")}>
                <option value="">Select category</option>
                {categories.map((cat) => (
                  <option key={cat.id} value={cat.id}>{cat.name}</option>
                ))}
              </Select>
            ) : (
              <Input label="Category ID" error={form.formState.errors.category_id?.message} {...form.register("category_id")} />
            )}
            <div className="flex flex-wrap gap-3">
              <Button type="submit" loading={form.formState.isSubmitting}>
                <Store className="h-4 w-4" />
                Update
              </Button>
              <Button type="button" variant="secondary" onClick={handleToggle}>
                <ShieldAlert className="h-4 w-4" />
                Toggle Active
              </Button>
              <Button type="button" variant="danger" onClick={handleDelete}>
                <Trash2 className="h-4 w-4" />
                Delete
              </Button>
            </div>
          </form>
        </Card>

        <div className="space-y-6">
          {updatedProduct ? (
            <Card className="space-y-3">
              <p className="font-medium text-text-primary">Last saved:</p>
              <div className="grid gap-2 text-sm text-text-secondary">
                <p>Title: <span className="text-text-primary">{updatedProduct.title}</span></p>
                <p>Price: <span className="text-accent">{formatCurrency(updatedProduct.price)}</span></p>
                <p>Quantity: <span className="text-text-primary">{updatedProduct.quantity}</span></p>
                <p>Status: <Badge tone={updatedProduct.is_active ? "green" : "red"}>{updatedProduct.is_active ? "Active" : "Inactive"}</Badge></p>
              </div>
            </Card>
          ) : null}
          <ImageForm productId={productId} />
        </div>
      </div>
    </AnimatedPage>
  );
}
