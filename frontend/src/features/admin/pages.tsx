import { useCallback, useEffect, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { FolderPlus, Save, ShieldCheck } from "lucide-react";
import { useForm } from "react-hook-form";
import toast from "react-hot-toast";
import { z } from "zod";

import {
  createAdminCategory,
  getAnalyticsSummary,
  listAdminCategories,
  listAdminProducts,
  listAdminSellers,
  moderateProduct,
  moderateSeller,
  updateAdminCategory,
} from "@/lib/api/admin";
import {
  ADMIN_STALE_MS,
  adminCacheKeys,
  invalidateAdminCache,
  invalidateAdminCacheByPrefix,
} from "@/lib/admin-data-cache";
import { getErrorMessage } from "@/lib/api/client";
import { useAdminQuery } from "@/hooks/use-admin-query";
import { formatDate, sentenceCase } from "@/lib/utils";
import type { AdminProduct, AdminSeller, Category } from "@/types/api";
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
  StatCard,
  SurfaceTable,
  TableCell,
  TableRow,
  Textarea,
} from "@/components/ui/primitives";

const sellerSchema = z.object({
  status: z.enum(["pending", "approved", "rejected"]),
  moderation_notes: z.string().max(1000).optional().or(z.literal("")),
});

const productSchema = z.object({
  moderation_status: z.enum(["pending", "approved", "hidden", "rejected"]),
  is_active: z.enum(["keep", "true", "false"]),
});

const categoryCreateSchema = z.object({
  name: z.string().min(2, "Minimum 2 characters.").max(100),
});

const categoryUpdateSchema = z.object({
  name: z.string().max(100).optional().or(z.literal("")),
  is_active: z.enum(["true", "false"]),
});

function SellerModerationRow({
  seller,
  onSaved,
}: {
  seller: AdminSeller;
  onSaved: (seller: AdminSeller) => void;
}) {
  const form = useForm<z.infer<typeof sellerSchema>>({
    resolver: zodResolver(sellerSchema),
    defaultValues: { status: seller.status, moderation_notes: seller.moderation_notes ?? "" },
  });

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const updated = await moderateSeller(seller.id, {
        status: values.status,
        moderation_notes: values.moderation_notes || null,
      });
      invalidateAdminCacheByPrefix("admin:sellers");
      invalidateAdminCache(adminCacheKeys.analytics);
      onSaved(updated);
      toast.success("Seller updated.");
    } catch (error) {
      toast.error(getErrorMessage(error, "Unable to moderate seller."));
    }
  });

  return (
    <TableRow>
      <TableCell>
        <div>
          <p className="font-medium text-text-primary">{seller.store_name}</p>
          <p className="text-xs text-text-muted">{seller.full_name}</p>
        </div>
      </TableCell>
      <TableCell>{seller.email}</TableCell>
      <TableCell>
        <Badge tone={seller.status === "approved" ? "green" : seller.status === "rejected" ? "red" : "yellow"}>
          {sentenceCase(seller.status)}
        </Badge>
      </TableCell>
      <TableCell>{formatDate(seller.created_at)}</TableCell>
      <TableCell className="min-w-[300px]">
        <form className="space-y-3" onSubmit={onSubmit}>
          <Select error={form.formState.errors.status?.message} {...form.register("status")}>
            <option value="pending">Pending</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
          </Select>
          <Textarea
            className="min-h-[80px]"
            placeholder="Moderation notes..."
            error={form.formState.errors.moderation_notes?.message}
            {...form.register("moderation_notes")}
          />
          <Button type="submit" loading={form.formState.isSubmitting}>
            <Save className="h-4 w-4" />
            Save
          </Button>
        </form>
      </TableCell>
    </TableRow>
  );
}

function ProductModerationRow({
  product,
  onSaved,
}: {
  product: AdminProduct;
  onSaved: (product: AdminProduct) => void;
}) {
  const form = useForm<z.infer<typeof productSchema>>({
    resolver: zodResolver(productSchema),
    defaultValues: { moderation_status: product.moderation_status, is_active: "keep" },
  });

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const updated = await moderateProduct(product.id, {
        moderation_status: values.moderation_status,
        is_active: values.is_active === "keep" ? null : values.is_active === "true",
      });
      invalidateAdminCache(adminCacheKeys.products);
      invalidateAdminCache(adminCacheKeys.analytics);
      onSaved(updated);
      toast.success("Product moderation updated.");
    } catch (error) {
      toast.error(getErrorMessage(error, "Unable to moderate product."));
    }
  });

  return (
    <TableRow>
      <TableCell>
        <div>
          <p className="font-medium text-text-primary">{product.title}</p>
          <p className="text-xs text-text-muted">{product.seller_name}</p>
        </div>
      </TableCell>
      <TableCell>{product.category_name}</TableCell>
      <TableCell>
        <Badge tone={product.moderation_status === "approved" ? "green" : product.moderation_status === "rejected" ? "red" : "yellow"}>
          {sentenceCase(product.moderation_status)}
        </Badge>
      </TableCell>
      <TableCell>{product.quantity}</TableCell>
      <TableCell>
        <Badge tone={product.is_active ? "green" : "red"}>
          {product.is_active ? "Active" : "Inactive"}
        </Badge>
      </TableCell>
      <TableCell className="min-w-[240px]">
        <form className="space-y-3" onSubmit={onSubmit}>
          <Select error={form.formState.errors.moderation_status?.message} {...form.register("moderation_status")}>
            <option value="pending">Pending</option>
            <option value="approved">Approved</option>
            <option value="hidden">Hidden</option>
            <option value="rejected">Rejected</option>
          </Select>
          <Select error={form.formState.errors.is_active?.message} {...form.register("is_active")}>
            <option value="keep">Keep current</option>
            <option value="true">Force active</option>
            <option value="false">Force inactive</option>
          </Select>
          <Button type="submit" loading={form.formState.isSubmitting}>
            <ShieldCheck className="h-4 w-4" />
            Save
          </Button>
        </form>
      </TableCell>
    </TableRow>
  );
}

function CategoryRow({
  category,
  onSaved,
}: {
  category: Category;
  onSaved: (category: Category) => void;
}) {
  const form = useForm<z.infer<typeof categoryUpdateSchema>>({
    resolver: zodResolver(categoryUpdateSchema),
    defaultValues: { name: category.name, is_active: String(category.is_active) as "true" | "false" },
  });

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const updated = await updateAdminCategory(category.id, {
        name: values.name || null,
        is_active: values.is_active === "true",
      });
      onSaved(updated);
      toast.success("Category updated.");
    } catch (error) {
      toast.error(getErrorMessage(error, "Unable to update category."));
    }
  });

  return (
    <TableRow>
      <TableCell>
        <div>
          <p className="font-medium text-text-primary">{category.name}</p>
          <p className="text-xs text-text-muted">{category.slug}</p>
        </div>
      </TableCell>
      <TableCell>
        <Badge tone={category.is_active ? "green" : "red"}>
          {category.is_active ? "Active" : "Inactive"}
        </Badge>
      </TableCell>
      <TableCell>{formatDate(category.updated_at)}</TableCell>
      <TableCell className="min-w-[300px]">
        <form className="grid gap-3 sm:grid-cols-[1fr_120px_auto]" onSubmit={onSubmit}>
          <Input error={form.formState.errors.name?.message} {...form.register("name")} />
          <Select error={form.formState.errors.is_active?.message} {...form.register("is_active")}>
            <option value="true">Active</option>
            <option value="false">Inactive</option>
          </Select>
          <Button type="submit" loading={form.formState.isSubmitting} className="h-fit">
            <Save className="h-4 w-4" />
          </Button>
        </form>
      </TableCell>
    </TableRow>
  );
}

export function AdminAnalyticsPage() {
  const { data: analytics, loading, error } = useAdminQuery(
    adminCacheKeys.analytics,
    getAnalyticsSummary,
    { staleMs: ADMIN_STALE_MS.analytics },
  );

  useEffect(() => {
    if (error) {
      toast.error(getErrorMessage(error, "Unable to load analytics."));
    }
  }, [error]);

  return (
    <AnimatedPage>
      <SectionHeading eyebrow="Admin" title="Platform Analytics" description="Key metrics from your marketplace." />
      {loading || !analytics ? (
        <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="h-[140px]" />
          ))}
        </div>
      ) : (
        <div className="grid gap-6 md:grid-cols-2 xl:grid-cols-4">
          <StatCard title="Total Users" value={analytics.total_users} />
          <StatCard title="Total Sellers" value={analytics.total_sellers} />
          <StatCard title="Approved Sellers" value={analytics.approved_sellers} />
          <StatCard title="Total Products" value={analytics.total_products} />
          <StatCard title="Active Products" value={analytics.active_products} />
          <StatCard title="Pending Products" value={analytics.pending_products} />
          <StatCard title="Paid Orders" value={analytics.total_orders} />
          <StatCard title="Gross Revenue (Paid)" value={analytics.gross_revenue} money />
        </div>
      )}
    </AnimatedPage>
  );
}

export function AdminSellersPage() {
  const [statusFilter, setStatusFilter] = useState<"" | "pending" | "approved" | "rejected">("");
  const fetchSellers = useCallback(
    () => listAdminSellers(statusFilter),
    [statusFilter],
  );
  const {
    data: sellers,
    loading,
    error,
    setData: setSellers,
  } = useAdminQuery(adminCacheKeys.sellers(statusFilter), fetchSellers, {
    staleMs: ADMIN_STALE_MS.sellers,
    deps: [statusFilter],
  });

  useEffect(() => {
    if (error) {
      toast.error(getErrorMessage(error, "Unable to load sellers."));
    }
  }, [error]);

  return (
    <AnimatedPage className="space-y-8">
      <SectionHeading eyebrow="Admin" title="Seller Moderation" description="Approve or reject seller profiles." />

      <div className="flex gap-2">
        {(["", "pending", "approved", "rejected"] as const).map((status) => (
          <button
            key={status}
            onClick={() => setStatusFilter(status)}
            className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
              statusFilter === status
                ? "bg-accent text-base"
                : "bg-elevated text-text-secondary hover:text-text-primary"
            }`}
          >
            {status ? sentenceCase(status) : "All"}
          </button>
        ))}
      </div>

      {loading ? (
        <Skeleton className="h-[320px]" />
      ) : sellers?.length ? (
        <SurfaceTable columns={["Store", "Email", "Status", "Joined", "Actions"]}>
          {sellers.map((seller) => (
            <SellerModerationRow
              key={seller.id}
              seller={seller}
              onSaved={(updated) =>
                setSellers((current) => (current ?? []).map((s) => (s.id === updated.id ? updated : s)))
              }
            />
          ))}
        </SurfaceTable>
      ) : (
        <EmptyState title="No sellers found" description="Try another filter or wait for seller registrations." />
      )}
    </AnimatedPage>
  );
}

export function AdminProductsPage() {
  const {
    data: products,
    loading,
    error,
    setData: setProducts,
  } = useAdminQuery(adminCacheKeys.products, listAdminProducts, {
    staleMs: ADMIN_STALE_MS.products,
  });

  useEffect(() => {
    if (error) {
      toast.error(getErrorMessage(error, "Unable to load products."));
    }
  }, [error]);

  return (
    <AnimatedPage className="space-y-8">
      <SectionHeading eyebrow="Admin" title="Product Moderation" description="Review and moderate seller products." />
      {loading ? (
        <Skeleton className="h-[320px]" />
      ) : products?.length ? (
        <SurfaceTable columns={["Product", "Category", "Moderation", "Qty", "Active", "Actions"]}>
          {products.map((product) => (
            <ProductModerationRow
              key={product.id}
              product={product}
              onSaved={(updated) =>
                setProducts((current) => (current ?? []).map((p) => (p.id === updated.id ? updated : p)))
              }
            />
          ))}
        </SurfaceTable>
      ) : (
        <EmptyState title="No products" description="Products will appear once sellers submit inventory." />
      )}
    </AnimatedPage>
  );
}

export function AdminCategoriesPage() {
  const {
    data: categories,
    loading,
    error,
    setData: setCategories,
  } = useAdminQuery(adminCacheKeys.categories, listAdminCategories, {
    staleMs: ADMIN_STALE_MS.categories,
  });
  const createForm = useForm<z.infer<typeof categoryCreateSchema>>({
    resolver: zodResolver(categoryCreateSchema),
    defaultValues: { name: "" },
  });

  useEffect(() => {
    if (error) {
      toast.error(getErrorMessage(error, "Unable to load categories."));
    }
  }, [error]);

  const onCreate = createForm.handleSubmit(async (values) => {
    try {
      const created = await createAdminCategory(values.name);
      invalidateAdminCache(adminCacheKeys.categories);
      setCategories((c) => [...(c ?? []), created].sort((a, b) => a.name.localeCompare(b.name)));
      createForm.reset({ name: "" });
      toast.success("Category created.");
    } catch (error) {
      toast.error(getErrorMessage(error, "Unable to create category."));
    }
  });

  return (
    <AnimatedPage className="space-y-8">
      <SectionHeading eyebrow="Admin" title="Categories" description="Manage marketplace product categories." />

      <Card>
        <form className="grid gap-4 md:grid-cols-[1fr_auto]" onSubmit={onCreate}>
          <Input
            label="New category"
            placeholder="e.g. Home & Living"
            error={createForm.formState.errors.name?.message}
            {...createForm.register("name")}
          />
          <Button type="submit" loading={createForm.formState.isSubmitting} className="h-fit md:self-end">
            <FolderPlus className="h-4 w-4" />
            Create
          </Button>
        </form>
      </Card>

      {loading ? (
        <Skeleton className="h-[320px]" />
      ) : categories?.length ? (
        <SurfaceTable columns={["Category", "Status", "Updated", "Edit"]}>
          {categories.map((category) => (
            <CategoryRow
              key={category.id}
              category={category}
              onSaved={(updated) => {
                invalidateAdminCache(adminCacheKeys.categories);
                setCategories((c) => (c ?? []).map((cat) => (cat.id === updated.id ? updated : cat)));
              }}
            />
          ))}
        </SurfaceTable>
      ) : (
        <EmptyState title="No categories" description="Create the first category to enable product assignment." />
      )}
    </AnimatedPage>
  );
}
