import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";

import { useAuthStore } from "@/store/auth-store";
import type { ApiErrorResponse, TokenResponse } from "@/types/api";

type RetriableConfig = InternalAxiosRequestConfig & { _retry?: boolean };

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

const refreshClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
});

let refreshPromise: Promise<TokenResponse> | null = null;
let interceptorsAttached = false;

function shouldSkipRefresh(config?: InternalAxiosRequestConfig) {
  const url = config?.url ?? "";
  return url.includes("/auth/token") || url.includes("/auth/refresh") || url.includes("/auth/logout");
}

async function refreshSession(refreshToken: string) {
  if (!refreshPromise) {
    refreshPromise = refreshClient
      .post<TokenResponse>("/api/v1/auth/refresh", { refresh_token: refreshToken })
      .then((response) => response.data)
      .finally(() => {
        refreshPromise = null;
      });
  }

  return refreshPromise;
}

export function attachApiInterceptors() {
  if (interceptorsAttached) return;
  interceptorsAttached = true;

  api.interceptors.request.use((config) => {
    const accessToken = useAuthStore.getState().accessToken;
    if (accessToken) {
      config.headers.set("Authorization", `Bearer ${accessToken}`);
    }
    return config;
  });

  api.interceptors.response.use(
    (response) => response,
    async (error: AxiosError<ApiErrorResponse>) => {
      const config = error.config as RetriableConfig | undefined;
      const status = error.response?.status;
      const refreshToken = useAuthStore.getState().refreshToken;

      if (!config || status !== 401 || config._retry || !refreshToken || shouldSkipRefresh(config)) {
        return Promise.reject(error);
      }

      config._retry = true;

      try {
        const tokens = await refreshSession(refreshToken);
        useAuthStore.getState().setSession(tokens);
        config.headers.set("Authorization", `Bearer ${tokens.access_token}`);
        return api(config);
      } catch (refreshError) {
        useAuthStore.getState().clearSession();
        return Promise.reject(refreshError);
      }
    },
  );
}

export function getErrorMessage(error: unknown, fallback = "Something went wrong.") {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") {
      return detail;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0];
      if (typeof first === "object" && first !== null && "msg" in first) {
        return String(first.msg);
      }
      return String(first);
    }
    return error.message ?? fallback;
  }

  if (error instanceof Error) {
    return error.message;
  }

  return fallback;
}
