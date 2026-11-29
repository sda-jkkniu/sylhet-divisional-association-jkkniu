/**HTTP client for the SDA backend (Phase 9 Step 2).

The backend URL comes from ``NEXT_PUBLIC_API_URL`` (see
``frontend/.env.local``; ``http://localhost:8000`` for local
development). All requests send ``credentials: "include"`` so the
backend's httpOnly auth cookies travel with them.
 */

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  code: string | null;

  constructor(status: number, code: string | null, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...(init.headers ?? {}),
      },
    });
  } catch {
    // Backend unreachable (server down, wrong URL, no network).
    throw new ApiError(0, "network_error", "Network error.");
  }
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) {
    const error = (body as { error?: { code?: string; message?: string } })
      ?.error;
    throw new ApiError(
      response.status,
      error?.code ?? null,
      error?.message ?? `Request failed (${response.status}).`,
    );
  }
  return body as T;
}
