import { jwtDecode } from "jwt-decode";
import { create } from "zustand";
import { persist } from "zustand/middleware";

import type { DecodedAccessToken, TokenResponse, UserRole } from "@/types/api";

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  role: UserRole | null;
  userId: string | null;
  hydrated: boolean;
  setSession: (tokens: TokenResponse) => void;
  clearSession: () => void;
  markHydrated: () => void;
}

function decodeSession(accessToken: string) {
  const decoded = jwtDecode<DecodedAccessToken>(accessToken);
  return {
    role: decoded.role,
    userId: decoded.sub,
  };
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      refreshToken: null,
      role: null,
      userId: null,
      hydrated: false,
      setSession: (tokens) => {
        const session = decodeSession(tokens.access_token);
        set({
          accessToken: tokens.access_token,
          refreshToken: tokens.refresh_token,
          role: session.role,
          userId: session.userId,
        });
      },
      clearSession: () =>
        set({
          accessToken: null,
          refreshToken: null,
          role: null,
          userId: null,
        }),
      markHydrated: () => set({ hydrated: true }),
    }),
    {
      name: "buykaro-auth",
      partialize: (state) => ({
        accessToken: state.accessToken,
        refreshToken: state.refreshToken,
        role: state.role,
        userId: state.userId,
      }),
      onRehydrateStorage: () => (state) => {
        state?.markHydrated();
      },
    },
  ),
);

export function roleHome(role: UserRole | null) {
  switch (role) {
    case "admin":
      return "/admin/analytics";
    case "seller":
      return "/seller";
    case "consumer":
      return "/app/orders";
    default:
      return "/";
  }
}

/** Where to send the user immediately after sign-in (OAuth or credentials). */
export function postSignInRedirect(role: UserRole | null) {
  return roleHome(role);
}
