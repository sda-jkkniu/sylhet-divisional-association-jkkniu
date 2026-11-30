/**Auth API calls (Phase 9 Step 2).

Login, logout, change-password and "who am I" against the backend
auth endpoints from Phase 8. Cookies are httpOnly and travel via
``credentials: "include"`` — no token is ever stored in
localStorage or in JavaScript state.
 */

import { apiFetch, AUTH_REFRESH_PATH } from "./client";

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  roles: string[];
  permissions: string[];
  must_change_password: boolean;
}

export interface LoginResponse {
  user: AuthUser;
}

export function loginApi(
  email: string,
  password: string,
): Promise<LoginResponse> {
  return apiFetch<LoginResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function logoutApi(): Promise<{ message: string }> {
  return apiFetch<{ message: string }>("/api/v1/auth/logout", {
    method: "POST",
  });
}

/** Rotate the refresh token (Batch 1). Goes through apiFetch, which
 * never retries auth endpoints — a 401 here means the session is
 * really dead. The automatic 401 → refresh → retry flow lives in
 * client.ts and calls the same endpoint directly. */
export function refreshApi(): Promise<{ detail: string }> {
  return apiFetch<{ detail: string }>(AUTH_REFRESH_PATH, {
    method: "POST",
  });
}

export function changePasswordApi(
  currentPassword: string,
  newPassword: string,
): Promise<{ message: string }> {
  return apiFetch<{ message: string }>("/api/v1/auth/change-password", {
    method: "POST",
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
  });
}

export function meApi(): Promise<{ user: AuthUser }> {
  return apiFetch<{ user: AuthUser }>("/api/v1/auth/me");
}

export function forgotPasswordApi(email: string): Promise<{ detail: string }> {
  return apiFetch<{ detail: string }>("/api/v1/auth/forgot-password", {
    method: "POST",
    body: JSON.stringify({ email }),
  });
}

export function resetPasswordApi(
  token: string,
  newPassword: string,
): Promise<{ detail: string }> {
  return apiFetch<{ detail: string }>("/api/v1/auth/reset-password", {
    method: "POST",
    body: JSON.stringify({ token, new_password: newPassword }),
  });
}
