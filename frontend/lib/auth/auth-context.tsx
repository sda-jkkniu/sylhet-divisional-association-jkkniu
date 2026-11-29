/**Login state for the whole site (Phase 9 Step 2).

On mount, asks the backend who is logged in (``GET /auth/me`` —
the httpOnly cookie proves the session). ``login`` and ``logout``
update that state; pages read ``user`` to show the name and the
Logout button in the header.
 */

"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  Suspense,
  type ReactNode,
} from "react";
import { usePathname, useRouter } from "next/navigation";
import {
  changePasswordApi,
  loginApi,
  logoutApi,
  meApi,
  type AuthUser,
} from "@/lib/api/auth";

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<AuthUser>;
  logout: () => Promise<void>;
  changePassword: (
    currentPassword: string,
    newPassword: string,
  ) => Promise<void>;
}

const AuthContext = createContext<AuthContextValue>({
  user: null,
  loading: true,
  login: async () => {
    throw new Error("AuthProvider is missing.");
  },
  logout: async () => {},
  changePassword: async () => {},
});

function ForcedPasswordRedirect() {
  // Phase 15 Step 1 — a one-time temporary password must be
  // changed before anything else: send the user to the
  // change-password page from every other route. This lives in
  // its own component under <Suspense> because usePathname
  // cannot run during static prerendering (Next.js 16 rule).
  const { user, loading } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (
      !loading &&
      user !== null &&
      user.must_change_password &&
      pathname !== "/account/change-password"
    ) {
      router.replace("/account/change-password");
    }
  }, [loading, user, pathname, router]);
  return null;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    meApi()
      .then(({ user: me }) => {
        if (!cancelled) setUser(me);
      })
      .catch(() => {
        // Not logged in (401) or backend unreachable — stay logged out.
        if (!cancelled) setUser(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const { user: loggedIn } = await loginApi(email, password);
    setUser(loggedIn);
    return loggedIn;
  }, []);

  const logout = useCallback(async () => {
    try {
      await logoutApi();
    } catch {
      // The cookie may already be gone — still clear local state.
    }
    setUser(null);
  }, []);

  const changePassword = useCallback(
    async (currentPassword: string, newPassword: string) => {
      await changePasswordApi(currentPassword, newPassword);
      // A password change revokes every refresh token, so the
      // session ends here — the user logs in again with the new one.
      setUser(null);
    },
    [],
  );

  const value = useMemo(
    () => ({ user, loading, login, logout, changePassword }),
    [user, loading, login, logout, changePassword],
  );

  return (
    <AuthContext.Provider value={value}>
      <Suspense fallback={null}>
        <ForcedPasswordRedirect />
      </Suspense>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
