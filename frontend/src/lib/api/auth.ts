import { api } from "@/lib/api/client";
import type { TokenResponse, UserRole } from "@/types/api";

export type RegisterRole = Extract<UserRole, "consumer" | "seller">;

export interface RegisterPayload {
  email: string;
  username: string;
  full_name: string;
  password: string;
  role: RegisterRole;
}

export async function registerUser(payload: RegisterPayload) {
  const response = await api.post<{ message: string }>("/api/v1/auth/register", payload);
  return response.data;
}

export async function verifyEmail(token: string) {
  const response = await api.post<{ message: string }>("/api/v1/auth/verify-email", { token });
  return response.data;
}

export async function loginUser(email: string, password: string) {
  const payload = new URLSearchParams();
  payload.append("username", email);
  payload.append("password", password);

  const response = await api.post<TokenResponse>("/api/v1/auth/token", payload, {
    headers: {
      "Content-Type": "application/x-www-form-urlencoded",
    },
  });

  return response.data;
}

export async function forgotPassword(email: string) {
  const response = await api.post<{ message: string }>("/api/v1/auth/forgot-password", { email });
  return response.data;
}

export async function resetPassword(payload: { email: string; otp: string; new_password: string }) {
  const response = await api.post<{ message: string }>("/api/v1/auth/reset-password", payload);
  return response.data;
}

export async function logoutUser(refreshToken: string) {
  await api.post("/api/v1/auth/logout", { refresh_token: refreshToken });
}

export function getGoogleLoginUrl(role?: RegisterRole) {
  const baseURL = import.meta.env.VITE_API_BASE_URL ?? "";
  const url = baseURL
    ? new URL("/api/v1/auth/google/login", baseURL)
    : new URL("/api/v1/auth/google/login", window.location.origin);
  if (role) {
    url.searchParams.set("role", role);
  }
  return baseURL ? url.toString() : `${url.pathname}${url.search}`;
}
