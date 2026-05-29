import { useEffect, useState, type ReactNode } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Chrome, KeyRound, Mail, ShieldCheck, Store, UserPlus } from "lucide-react";
import { useForm } from "react-hook-form";
import toast from "react-hot-toast";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { z } from "zod";

import {
  forgotPassword,
  getGoogleLoginUrl,
  loginUser,
  registerUser,
  resetPassword,
  verifyEmail,
} from "@/lib/api/auth";
import type { RegisterRole } from "@/lib/api/auth";
import { getErrorMessage } from "@/lib/api/client";
import { preloadConsumerHome } from "@/lib/consumer-prefetch";
import { preloadSellerHomeAsync } from "@/lib/seller-prefetch";
import { cn } from "@/lib/utils";
import { postSignInRedirect, useAuthStore } from "@/store/auth-store";
import { AnimatedPage, Button, Card, Input } from "@/components/ui/primitives";

const loginSchema = z.object({
  email: z.email(),
  password: z.string().min(8, "Minimum 8 characters."),
});

const registerSchema = z.object({
  full_name: z.string().min(2, "Enter your full name."),
  username: z.string().min(3, "Minimum 3 characters.").max(50),
  email: z.email(),
  password: z.string().min(8, "Minimum 8 characters."),
});

type RegisterFormValues = z.infer<typeof registerSchema>;

const verifySchema = z.object({
  token: z.string().min(1, "Token is required."),
});

const resetSchema = z.object({
  email: z.email(),
  otp: z.string().length(6, "OTP must be 6 characters."),
  new_password: z.string().min(8, "Minimum 8 characters."),
});

const AUTH_HERO_IMAGES = [
  {
    src: "https://images.unsplash.com/photo-1441986300917-64674bd600d8?auto=format&fit=crop&w=1200&q=80",
    alt: "Curated products in a modern marketplace",
  },
  {
    src: "https://images.unsplash.com/photo-1523275335684-37898b6baf30?auto=format&fit=crop&w=1200&q=80",
    alt: "Premium product on display",
  },
  {
    src: "https://images.unsplash.com/photo-1469334031218-e382a71b716b?auto=format&fit=crop&w=1200&q=80",
    alt: "Fashion and lifestyle retail",
  },
  {
    src: "https://images.unsplash.com/photo-1556742049-0cfed4f6a45d?auto=format&fit=crop&w=1200&q=80",
    alt: "Seamless checkout experience",
  },
  {
    src: "https://images.unsplash.com/photo-1607082349566-187342175e2f?auto=format&fit=crop&w=1200&q=80",
    alt: "Shopping bags and retail",
  },
] as const;

const SLIDE_INTERVAL_MS = 2400;
const FIRST_SLIDE_DELAY_MS = 600;

function AuthHeroSlideshow() {
  const [activeIndex, setActiveIndex] = useState(0);
  const [hovered, setHovered] = useState(false);

  useEffect(() => {
    AUTH_HERO_IMAGES.forEach((image) => {
      const img = new Image();
      img.src = image.src;
    });
  }, []);

  useEffect(() => {
    if (!hovered) return;

    const advance = () => {
      setActiveIndex((current) => (current + 1) % AUTH_HERO_IMAGES.length);
    };

    const firstTimer = window.setTimeout(advance, FIRST_SLIDE_DELAY_MS);
    const timer = window.setInterval(advance, SLIDE_INTERVAL_MS);

    return () => {
      window.clearTimeout(firstTimer);
      window.clearInterval(timer);
    };
  }, [hovered]);

  return (
    <div
      className="group relative aspect-[4/3] overflow-hidden bg-elevated"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
    >
      {AUTH_HERO_IMAGES.map((image, index) => (
        <img
          key={image.src}
          src={image.src}
          alt={image.alt}
          loading={index === 0 ? "eager" : "lazy"}
          decoding="async"
          referrerPolicy="no-referrer"
          className={cn(
            "absolute inset-0 h-full w-full object-cover transition-opacity duration-700 ease-in-out",
            index === activeIndex ? "opacity-100 z-10" : "opacity-0 z-0",
          )}
        />
      ))}
      <div className="pointer-events-none absolute inset-0 z-20 bg-gradient-to-t from-base/90 via-base/20 to-transparent" />
      <div className="absolute bottom-4 left-1/2 z-30 flex -translate-x-1/2 gap-2">
        {AUTH_HERO_IMAGES.map((image, index) => (
          <button
            key={image.src}
            type="button"
            aria-label={`Show slide ${index + 1}`}
            onClick={() => setActiveIndex(index)}
            className={cn(
              "h-1.5 rounded-full transition-all duration-300",
              index === activeIndex ? "w-6 bg-accent" : "w-1.5 bg-text-muted/60 hover:bg-text-muted",
            )}
          />
        ))}
      </div>
      <p
        className={cn(
          "pointer-events-none absolute right-4 top-4 z-30 rounded-full bg-base/70 px-3 py-1 text-xs font-medium text-text-secondary backdrop-blur transition-opacity duration-300",
          hovered ? "opacity-100" : "opacity-0",
        )}
      >
        Hover to browse
      </p>
    </div>
  );
}

function AuthShell({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <AnimatedPage className="grid min-h-[70vh] gap-8 lg:grid-cols-2 lg:items-center">
      <div className="hidden lg:block">
        <div className="overflow-hidden rounded-lg border border-border bg-surface">
          <AuthHeroSlideshow />
          <div className="space-y-4 p-8">
            <span className="font-display text-3xl font-bold text-accent">BuyKaro</span>
            <h2 className="font-display text-2xl font-semibold leading-tight text-text-primary">
              Shop curated goods.<br />Sell with confidence.
            </h2>
            <p className="leading-relaxed text-text-secondary">
              A refined marketplace where quality sellers meet thoughtful buyers — simple to browse,
              easy to trust, and built for everyday shopping.
            </p>
          </div>
        </div>
      </div>

      <div>
        <Card className="mx-auto w-full max-w-md space-y-6">
          <div className="space-y-2">
            <h1 className="font-display text-2xl font-semibold text-text-primary">{title}</h1>
            <p className="text-sm text-text-secondary">{subtitle}</p>
          </div>
          {children}
          {footer ? <div className="border-t border-border pt-4">{footer}</div> : null}
        </Card>
      </div>
    </AnimatedPage>
  );
}

function GoogleAuthLink({ label, className, role }: { label: string; className?: string; role?: RegisterRole }) {
  return (
    <a
      href={getGoogleLoginUrl(role)}
      className={cn(
        "inline-flex w-full items-center justify-center gap-2 rounded-md border border-border bg-elevated px-4 py-2.5 text-sm font-medium text-text-primary transition hover:bg-surface",
        className,
      )}
    >
      <Chrome className="h-4 w-4" />
      {label}
    </a>
  );
}

export function SignInForm() {
  const navigate = useNavigate();
  const setSession = useAuthStore((state) => state.setSession);
  const form = useForm<z.infer<typeof loginSchema>>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const tokens = await loginUser(values.email, values.password);
      setSession(tokens);
      const role = useAuthStore.getState().role;
      if (role === "seller") {
        await preloadSellerHomeAsync();
      } else {
        preloadConsumerHome();
      }
      toast.success("Welcome back!");
      navigate(postSignInRedirect(useAuthStore.getState().role));
    } catch (error) {
      toast.error(getErrorMessage(error, "Login failed."));
    }
  });

  return (
    <form className="space-y-4" onSubmit={onSubmit}>
      <Input label="Email" type="email" placeholder="you@example.com" error={form.formState.errors.email?.message} {...form.register("email")} />
      <Input label="Password" type="password" placeholder="Min 8 characters" error={form.formState.errors.password?.message} {...form.register("password")} />
      <Button type="submit" loading={form.formState.isSubmitting} className="w-full">
        <Mail className="h-4 w-4" />
        Sign in
      </Button>
      <div className="relative">
        <div className="absolute inset-0 flex items-center"><div className="w-full border-t border-border" /></div>
        <div className="relative flex justify-center"><span className="bg-surface px-2 text-xs text-text-muted">or</span></div>
      </div>
      <GoogleAuthLink label="Continue with Google" />
    </form>
  );
}

const signInFooter = (
  <div className="space-y-2 text-sm text-text-muted">
    <p>
      New here?{" "}
      <Link className="font-semibold text-accent" to="/register/consumer">Consumer</Link>
      {" or "}
      <Link className="font-semibold text-accent" to="/register/seller">Seller</Link>
    </p>
    <Link className="font-semibold text-accent" to="/forgot-password">Forgot password?</Link>
  </div>
);

export function LoginPage() {
  return (
    <AuthShell
      title="Sign in"
      subtitle="Welcome back — sign in to continue shopping or managing your store."
      footer={signInFooter}
    >
      <SignInForm />
    </AuthShell>
  );
}

function RegisterRolePage({ role }: { role: RegisterRole }) {
  const navigate = useNavigate();
  const form = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { full_name: "", username: "", email: "", password: "" },
  });

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const response = await registerUser({ ...values, role });
      toast.success(response.message);
      navigate("/login");
    } catch (error) {
      toast.error(getErrorMessage(error, "Registration failed."));
    }
  });

  const isSeller = role === "seller";

  return (
    <AuthShell
      title={isSeller ? "Create seller account" : "Create account"}
      subtitle={isSeller ? "Start selling on BuyKaro. Admin approval required." : "Join BuyKaro as a shopper."}
      footer={
        <div className="space-y-2 text-sm text-text-muted">
          <p>Already have an account? <Link className="font-semibold text-accent" to="/login">Sign in</Link></p>
          <p>
            {isSeller ? "Shopping instead? " : "Want to sell? "}
            <Link className="font-semibold text-accent" to={isSeller ? "/register/consumer" : "/register/seller"}>
              {isSeller ? "Consumer signup" : "Seller signup"}
            </Link>
          </p>
        </div>
      }
    >
      <form className="space-y-4" onSubmit={onSubmit}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Input label="Full name" error={form.formState.errors.full_name?.message} {...form.register("full_name")} />
          <Input label="Username" error={form.formState.errors.username?.message} {...form.register("username")} />
        </div>
        <Input label="Email" type="email" error={form.formState.errors.email?.message} {...form.register("email")} />
        <Input label="Password" type="password" placeholder="Min 8 characters" error={form.formState.errors.password?.message} {...form.register("password")} />
        {isSeller ? (
          <div className="rounded-md bg-accent-muted p-3 text-sm text-accent">
            Seller accounts require admin approval before you can list products.
          </div>
        ) : null}
        <Button type="submit" loading={form.formState.isSubmitting} className="w-full">
          {isSeller ? <Store className="h-4 w-4" /> : <UserPlus className="h-4 w-4" />}
          {isSeller ? "Create seller account" : "Create account"}
        </Button>
        <div className="relative">
          <div className="absolute inset-0 flex items-center"><div className="w-full border-t border-border" /></div>
          <div className="relative flex justify-center"><span className="bg-surface px-2 text-xs text-text-muted">or</span></div>
        </div>
        <GoogleAuthLink label={`Sign up with Google as ${role}`} role={role} />
      </form>
    </AuthShell>
  );
}

export function RegisterPage() {
  return <RegisterRolePage role="consumer" />;
}

export function ConsumerRegisterPage() {
  return <RegisterRolePage role="consumer" />;
}

export function SellerRegisterPage() {
  return <RegisterRolePage role="seller" />;
}

export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const tokenFromUrl = params.get("token") ?? "";
  const [autoVerifying, setAutoVerifying] = useState(false);
  const form = useForm<z.infer<typeof verifySchema>>({
    resolver: zodResolver(verifySchema),
    defaultValues: { token: tokenFromUrl },
  });

  const doVerify = async (token: string) => {
    try {
      const response = await verifyEmail(token);
      toast.success(response.message);
      navigate("/login", { replace: true });
    } catch (error) {
      toast.error(getErrorMessage(error, "Verification failed."));
    }
  };

  useEffect(() => {
    if (tokenFromUrl) {
      setAutoVerifying(true);
      doVerify(tokenFromUrl).finally(() => setAutoVerifying(false));
    }
  }, []);

  const onSubmit = form.handleSubmit(async (values) => {
    await doVerify(values.token);
  });

  if (autoVerifying) {
    return (
      <AuthShell title="Verifying email" subtitle="Please wait...">
        <div className="space-y-3">
          <div className="h-2 rounded-full bg-elevated">
            <div className="h-2 w-2/3 animate-pulse rounded-full bg-accent" />
          </div>
          <p className="text-sm text-text-muted">Verifying your token...</p>
        </div>
      </AuthShell>
    );
  }

  return (
    <AuthShell title="Verify email" subtitle="Enter the verification token from your email.">
      <form className="space-y-4" onSubmit={onSubmit}>
        <Input label="Verification token" error={form.formState.errors.token?.message} {...form.register("token")} />
        <Button type="submit" loading={form.formState.isSubmitting} className="w-full">
          <ShieldCheck className="h-4 w-4" />
          Verify
        </Button>
      </form>
    </AuthShell>
  );
}

export function ForgotPasswordPage() {
  const navigate = useNavigate();
  const [sendingOtp, setSendingOtp] = useState(false);
  const form = useForm<z.infer<typeof resetSchema>>({
    resolver: zodResolver(resetSchema),
    defaultValues: { email: "", otp: "", new_password: "" },
  });

  const sendOtp = async () => {
    const valid = await form.trigger("email");
    if (!valid) return;

    try {
      setSendingOtp(true);
      const response = await forgotPassword(form.getValues("email"));
      toast.success(response.message);
    } catch (error) {
      toast.error(getErrorMessage(error, "Unable to send OTP."));
    } finally {
      setSendingOtp(false);
    }
  };

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const response = await resetPassword(values);
      toast.success(response.message);
      navigate("/login", { replace: true });
    } catch (error) {
      toast.error(getErrorMessage(error, "Password reset failed."));
    }
  });

  return (
    <AuthShell
      title="Reset password"
      subtitle="Enter your email, get an OTP, then set a new password."
      footer={
        <Link to="/login" className="text-sm font-semibold text-accent">
          Back to sign in
        </Link>
      }
    >
      <form className="space-y-4" onSubmit={onSubmit}>
        <div className="flex gap-3">
          <div className="flex-1">
            <Input label="Email" type="email" placeholder="you@example.com" error={form.formState.errors.email?.message} {...form.register("email")} />
          </div>
          <Button type="button" variant="secondary" loading={sendingOtp} className="self-end" onClick={sendOtp}>
            Send OTP
          </Button>
        </div>
        <Input label="OTP" maxLength={6} placeholder="6-digit code" error={form.formState.errors.otp?.message} {...form.register("otp")} />
        <Input label="New password" type="password" placeholder="Min 8 characters" error={form.formState.errors.new_password?.message} {...form.register("new_password")} />
        <Button type="submit" loading={form.formState.isSubmitting} className="w-full">
          <KeyRound className="h-4 w-4" />
          Update password
        </Button>
      </form>
    </AuthShell>
  );
}

export function ResetPasswordPage() {
  return <ForgotPasswordPage />;
}

export function AuthCallbackPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const setSession = useAuthStore((state) => state.setSession);

  useEffect(() => {
    const accessToken = params.get("access_token");
    const refreshToken = params.get("refresh_token");

    if (!accessToken || !refreshToken) {
      toast.error("OAuth callback missing tokens.");
      navigate("/login", { replace: true });
      return;
    }

    void (async () => {
      try {
        setSession({ access_token: accessToken, refresh_token: refreshToken, token_type: "bearer" });
        const role = useAuthStore.getState().role;
        if (role === "seller") {
          await preloadSellerHomeAsync();
        } else {
          preloadConsumerHome();
        }
        toast.success("Google sign-in complete.");
        navigate(postSignInRedirect(useAuthStore.getState().role), { replace: true });
      } catch (error) {
        toast.error(getErrorMessage(error, "Unable to restore session."));
        navigate("/login", { replace: true });
      }
    })();
  }, [navigate, params, setSession]);

  return (
    <AuthShell title="Completing sign-in" subtitle="Redirecting to your workspace...">
      <div className="space-y-3">
        <div className="h-2 rounded-full bg-elevated">
          <div className="h-2 w-2/3 rounded-full bg-accent" />
        </div>
        <p className="text-sm text-text-muted">Please wait...</p>
      </div>
    </AuthShell>
  );
}
