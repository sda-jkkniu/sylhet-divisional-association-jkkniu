"use client";

import { Suspense, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useLanguage } from "@/lib/i18n/language-context";
import { useAuth } from "@/lib/auth/auth-context";
import { ApiError } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

// Phase 9 Step 2 — real login against POST /api/v1/auth/login.
// Wrong password answers the same generic error as an unknown
// email; a locked account (HTTP 423) gets a clear Bangla warning.
function LoginForm() {
  const { t } = useLanguage();
  const { user, loading, login } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const changed = searchParams.get("changed") === "1";

  useEffect(() => {
    if (!loading && user !== null) {
      // A temporary password goes straight to the change page.
      router.replace(
        user.must_change_password ? "/account/change-password" : "/",
      );
    }
  }, [loading, user, router]);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const loggedIn = await login(email.trim(), password);
      router.replace(
        loggedIn.must_change_password ? "/account/change-password" : "/",
      );
    } catch (err) {
      if (err instanceof ApiError && err.status === 423) {
        setError(t.auth.accountLocked);
      } else if (err instanceof ApiError && err.status === 401) {
        setError(t.auth.invalidCredentials);
      } else {
        setError(t.auth.networkError);
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-4 py-10 md:px-6">
      <Card>
        <CardHeader>
          <CardTitle className="text-2xl">{t.auth.loginTitle}</CardTitle>
          <p className="text-sm text-muted">{t.auth.loginDescription}</p>
        </CardHeader>
        <CardContent>
          {changed ? (
            <p className="mb-4 rounded-md bg-green-light px-3 py-2 text-sm font-medium text-green">
              {t.auth.passwordChanged}
            </p>
          ) : null}
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <label className="flex flex-col gap-1.5">
              <span className="text-sm font-medium">{t.auth.email}</span>
              <input
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                className="h-11 rounded-md border border-line bg-white px-3 text-base"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-sm font-medium">{t.auth.password}</span>
              <input
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                className="h-11 rounded-md border border-line bg-white px-3 text-base"
              />
            </label>
            {error ? (
              <p className="rounded-md bg-error/10 px-3 py-2 text-sm font-medium text-error" role="alert">
                {error}
              </p>
            ) : null}
            <Button type="submit" disabled={busy} className="h-11">
              {busy ? t.auth.loggingIn : t.auth.loginButton}
            </Button>
          </form>
          <p className="mt-4 text-center text-sm">
            <Link href="/forgot-password" className="font-medium text-primary hover:underline">
              {t.auth.forgotPassword}
            </Link>
          </p>
        </CardContent>
      </Card>
    </main>
  );
}

export default function Page() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
