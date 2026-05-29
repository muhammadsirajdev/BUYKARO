import { forwardRef, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import {
  motion,
  type HTMLMotionProps,
  type Transition,
} from "framer-motion";
import { AlertCircle, ArrowRight, LoaderCircle } from "lucide-react";

import { cn, formatCurrency } from "@/lib/utils";

export const pageTransition = {
  initial: { opacity: 0, y: 12 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0, y: 6 },
  transition: { duration: 0.3, ease: [0.16, 1, 0.3, 1] } satisfies Transition,
};

export function AnimatedPage({
  className,
  children,
  ...props
}: HTMLMotionProps<"div"> & { children: ReactNode }) {
  return (
    <motion.div className={cn("space-y-8", className)} {...pageTransition} {...props}>
      {children}
    </motion.div>
  );
}

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";

export function Button({
  className,
  variant = "primary",
  loading = false,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  loading?: boolean;
}) {
  const variants: Record<ButtonVariant, string> = {
    primary:
      "bg-accent text-base shadow-sm hover:bg-accent-hover focus-visible:ring-accent/40 font-semibold",
    secondary:
      "border border-border bg-surface text-text-primary hover:bg-elevated focus-visible:ring-accent/20",
    ghost:
      "bg-transparent text-text-secondary hover:bg-surface hover:text-text-primary focus-visible:ring-accent/20",
    danger: "bg-destructive text-white shadow-sm hover:bg-destructive/90 focus-visible:ring-destructive/40",
  };

  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-md px-4 py-2.5 text-sm font-medium transition duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-offset-base disabled:cursor-not-allowed disabled:opacity-50",
        variants[variant],
        className,
      )}
      {...props}
    >
      {loading ? <LoaderCircle className="h-4 w-4 animate-spin" /> : null}
      {props.children}
    </button>
  );
}

export const Input = forwardRef<
  HTMLInputElement,
  InputHTMLAttributes<HTMLInputElement> & { label?: string; error?: string }
>(function Input({ className, label, error, ...props }, ref) {
  return (
    <label className="space-y-2">
      {label ? <span className="text-sm font-medium text-text-secondary">{label}</span> : null}
      <input
        ref={ref}
        className={cn(
          "w-full rounded-md border border-border bg-surface px-4 py-3 text-sm text-text-primary transition placeholder:text-text-muted focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20",
          error && "border-destructive focus:border-destructive focus:ring-destructive/20",
          className,
        )}
        {...props}
      />
      {error ? <p className="text-sm text-destructive">{error}</p> : null}
    </label>
  );
});

export const Textarea = forwardRef<
  HTMLTextAreaElement,
  TextareaHTMLAttributes<HTMLTextAreaElement> & { label?: string; error?: string }
>(function Textarea({ className, label, error, ...props }, ref) {
  return (
    <label className="space-y-2">
      {label ? <span className="text-sm font-medium text-text-secondary">{label}</span> : null}
      <textarea
        ref={ref}
        className={cn(
          "min-h-[120px] w-full rounded-md border border-border bg-surface px-4 py-3 text-sm text-text-primary transition placeholder:text-text-muted focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20",
          error && "border-destructive focus:border-destructive focus:ring-destructive/20",
          className,
        )}
        {...props}
      />
      {error ? <p className="text-sm text-destructive">{error}</p> : null}
    </label>
  );
});

export const Select = forwardRef<
  HTMLSelectElement,
  SelectHTMLAttributes<HTMLSelectElement> & { label?: string; error?: string }
>(function Select({ className, label, error, children, ...props }, ref) {
  return (
    <label className="space-y-2">
      {label ? <span className="text-sm font-medium text-text-secondary">{label}</span> : null}
      <select
        ref={ref}
        className={cn(
          "w-full rounded-md border border-border bg-surface px-4 py-3 text-sm text-text-primary transition focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20",
          error && "border-destructive focus:border-destructive focus:ring-destructive/20",
          className,
        )}
        {...props}
      >
        {children}
      </select>
      {error ? <p className="text-sm text-destructive">{error}</p> : null}
    </label>
  );
});

export function Card({
  className,
  hover = false,
  children,
}: {
  className?: string;
  hover?: boolean;
  children: ReactNode;
}) {
  return (
    <motion.div
      whileHover={hover ? { y: -3 } : undefined}
      transition={{ duration: 0.2 }}
      className={cn(
        "rounded-lg border border-border bg-surface p-6 shadow-card",
        hover && "cursor-pointer hover:shadow-modal",
        className,
      )}
    >
      {children}
    </motion.div>
  );
}

export function Badge({
  tone = "neutral",
  children,
}: {
  tone?: "neutral" | "green" | "yellow" | "red" | "indigo" | "gold";
  children: ReactNode;
}) {
  const tones = {
    neutral: "bg-elevated text-text-secondary",
    green: "bg-success/15 text-success",
    yellow: "bg-accent-muted text-accent",
    red: "bg-destructive/15 text-destructive",
    indigo: "bg-info/15 text-info",
    gold: "bg-accent-muted text-accent",
  };

  return <span className={cn("inline-flex rounded-sm px-2.5 py-1 text-xs font-semibold", tones[tone])}>{children}</span>;
}

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        "rounded-md bg-gradient-to-r from-surface via-elevated to-surface bg-[length:200%_100%] animate-shimmer",
        className,
      )}
    />
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <Card className="border-dashed text-center">
      <div className="mx-auto flex max-w-lg flex-col items-center gap-4 py-8">
        <div className="rounded-lg bg-elevated p-4">
          <AlertCircle className="h-6 w-6 text-text-muted" />
        </div>
        <div className="space-y-2">
          <h3 className="font-display text-xl font-semibold text-text-primary">{title}</h3>
          <p className="text-sm leading-6 text-text-secondary">{description}</p>
        </div>
        {action}
      </div>
    </Card>
  );
}

export function SectionHeading({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
      <div className="space-y-2">
        {eyebrow ? <p className="text-sm font-semibold uppercase tracking-[0.2em] text-accent">{eyebrow}</p> : null}
        <div className="space-y-2">
          <h1 className="font-display text-3xl font-semibold tracking-tight text-text-primary md:text-4xl">{title}</h1>
          {description ? <p className="max-w-3xl text-sm leading-6 text-text-secondary">{description}</p> : null}
        </div>
      </div>
      {action}
    </div>
  );
}

export function StatCard({
  title,
  value,
  money = false,
  helper,
}: {
  title: string;
  value: number | string;
  money?: boolean;
  helper?: string;
}) {
  return (
    <Card hover>
      <div className="space-y-3">
        <p className="text-sm font-medium text-text-secondary">{title}</p>
        <p className="text-3xl font-semibold tracking-tight text-text-primary">
          {money ? formatCurrency(value) : value}
        </p>
        {helper ? <p className="text-sm text-text-muted">{helper}</p> : null}
      </div>
    </Card>
  );
}

export function SurfaceTable({
  columns,
  children,
}: {
  columns: string[];
  children: ReactNode;
}) {
  return (
    <div className="overflow-hidden rounded-lg border border-border bg-surface shadow-card">
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-border">
          <thead className="sticky top-0 bg-elevated/95 backdrop-blur">
            <tr>
              {columns.map((column) => (
                <th
                  key={column}
                  className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-[0.18em] text-text-muted"
                >
                  {column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">{children}</tbody>
        </table>
      </div>
    </div>
  );
}

export function TableRow({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return <tr className={cn("bg-surface transition hover:bg-elevated", className)}>{children}</tr>;
}

export function TableCell({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return <td className={cn("px-4 py-4 align-top text-sm text-text-secondary", className)}>{children}</td>;
}

export function InlineNotice({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="rounded-md border border-accent/30 bg-accent-muted p-4 text-sm text-accent">
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div>
          <p className="font-semibold">{title}</p>
          <p className="mt-1 text-accent/80">{description}</p>
        </div>
        {action}
      </div>
    </div>
  );
}

export function LinkHint({ children }: { children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-2 text-sm font-medium text-accent">
      {children}
      <ArrowRight className="h-4 w-4" />
    </span>
  );
}

export function Drawer({
  open,
  onClose,
  title,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
}) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50">
      <div
        className="absolute inset-0 bg-black/60 backdrop-blur-sm animate-fade-in"
        onClick={onClose}
      />
      <div className="absolute right-0 top-0 h-full w-full max-w-md animate-slide-in-right border-l border-border bg-base shadow-modal">
        <div className="flex h-full flex-col">
          <div className="flex items-center justify-between border-b border-border px-6 py-4">
            <h2 className="font-display text-lg font-semibold text-text-primary">{title}</h2>
            <button
              onClick={onClose}
              className="rounded-md p-2 text-text-muted transition hover:bg-surface hover:text-text-primary"
              aria-label="Close"
            >
              <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>
          <div className="flex-1 overflow-y-auto px-6 py-4">
            {children}
          </div>
        </div>
      </div>
    </div>
  );
}
