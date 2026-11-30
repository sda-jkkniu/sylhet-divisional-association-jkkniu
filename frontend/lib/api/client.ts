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

/** Path of the refresh endpoint. Auth endpoints never trigger a
 * refresh retry (their 401s are meaningful as-is), and the refresh
 * call itself goes through this same constant. */
export const AUTH_REFRESH_PATH = "/api/v1/auth/refresh";
const AUTH_PREFIX = "/api/v1/auth";

/** Single-flight refresh (Batch 1): at most one refresh request is
 * in flight per tab; concurrent 401s share it instead of each
 * firing their own refresh (which would look like token reuse and
 * revoke every token of the user).
 *
 * Known limitation: the single flight is per tab only. Two tabs
 * refreshing at the same moment can still race — one tab's token
 * is then seen as reused and all of the user's tokens are revoked.
 * That is the backend's reuse detection working as designed; the
 * user simply logs in again. */
let refreshInFlight: Promise<boolean> | null = null;

async function refreshSession(): Promise<boolean> {
  if (refreshInFlight === null) {
    refreshInFlight = (async () => {
      try {
        const response = await fetch(`${API_URL}${AUTH_REFRESH_PATH}`, {
          method: "POST",
          credentials: "include",
        });
        return response.ok;
      } catch {
        return false;
      } finally {
        refreshInFlight = null;
      }
    })();
  }
  return refreshInFlight;
}

/** Run one request; on a 401 from a non-auth endpoint, silently
 * refresh once and retry the original request exactly once — never
 * more, so a bad refresh cannot loop forever. Returns the response
 * the caller should read. Uploads (FormData) are deliberately
 * excluded — a retry would re-send the body — so only apiFetch and
 * apiDownload use this. */
async function fetchWithRefresh(
  doFetch: () => Promise<Response>,
  path: string,
): Promise<Response> {
  const first = await doFetch();
  if (first.status !== 401 || path.startsWith(AUTH_PREFIX)) return first;
  const refreshed = await refreshSession();
  if (!refreshed) return first;
  return doFetch();
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetchWithRefresh(
      () =>
        fetch(`${API_URL}${path}`, {
          ...init,
          credentials: "include",
          headers: {
            "Content-Type": "application/json",
            ...(init.headers ?? {}),
          },
        }),
      path,
    );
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

/**POST a multipart form (file uploads). No JSON Content-Type —
the browser sets the multipart boundary itself.
No refresh retry here (Batch 1): a retry would re-send the
FormData body, so a 401 surfaces as an error and the user logs
in again — uploads are rare admin actions, not background reads. */
export async function apiUploadFile<T>(
  path: string,
  formData: FormData,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method: "POST",
      body: formData,
      credentials: "include",
    });
  } catch {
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

/**GET a file (CSV export, document download, template) as a Blob. */
export async function apiDownload(path: string): Promise<Blob> {
  let response: Response;
  try {
    response = await fetchWithRefresh(
      () => fetch(`${API_URL}${path}`, { credentials: "include" }),
      path,
    );
  } catch {
    throw new ApiError(0, "network_error", "Network error.");
  }
  if (!response.ok) {
    let message = `Request failed (${response.status}).`;
    try {
      const body = (await response.json()) as {
        error?: { message?: string };
      };
      if (body.error?.message) message = body.error.message;
    } catch {
      // Keep the generic message.
    }
    throw new ApiError(response.status, null, message);
  }
  return response.blob();
}

/**Trigger a browser download for a Blob. */
export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
