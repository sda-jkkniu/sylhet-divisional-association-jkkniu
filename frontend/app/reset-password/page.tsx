"use client";

import { Suspense, useState, type FormEvent } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useLanguage } from "@/lib/i18n/language-context";
import { resetPasswordApi } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

// Phase 17 Step 1 — set a new password from the emailed reset link.
// The token comes from ?token=; without it the page asks for a new link.
function ResetPasswordForm() {
  const { t } = useLanguage();
  const searchParams = useSearchParams();
  const token = searchParams.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (password !== confirm) {
      setError(t.auth.passwordMismatch);
      return;
    }
    if (password.length < 8) {
      setError(t.auth.passwordTooShort);
      return;
    }
    setBusy(true);
    try {
      await resetPasswordApi(token, password);
      setDone(true);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 400 || err.status === 422)) {
        setError(t.auth.resetLinkInvalid);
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
          <CardTitle className="text-2xl">{t.auth.resetPasswordTitle}</CardTitle>
          <p className="text-sm text-muted">{t.auth.resetPasswordDescription}</p>
        </CardHeader>
        <CardContent>
          {done ? (
            <p className="rounded-md bg-green-light px-3 py-2 text-sm font-medium text-green">
              {t.auth.resetPasswordSuccess}
            </p>
          ) : token === "" ? (
            <p className="rounded-md bg-red-light px-3 py-2 text-sm text-red">
              {t.auth.resetLinkInvalid}
            </p>
          ) : (
            <form onSubmit={handleSubmit} className="flex flex-col gap-4">
              <label className="flex flex-col gap-1.5">
                <span className="text-sm font-medium">{t.auth.newPassword}</span>
                <input
                  type="password"
                  required
                  autoComplete="new-password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  className="h-11 rounded-md border border-line bg-white px-3 text-base"
                />
              </label>
              <label className="flex flex-col gap-1.5">
                <span className="text-sm font-medium">{t.auth.confirmPassword}</span>
                <input
                  type="password"
                  required
                  autoComplete="new-password"
                  value={confirm}
                  onChange={(event) => setConfirm(event.target.value)}
                  className="h-11 rounded-md border border-line bg-white px-3 text-base"
                />
              </label>
              {error ? (
                <p className="rounded-md bg-red-light px-3 py-2 text-sm text-red">
                  {error}
                </p>
              ) : null}
              <Button type="submit" disabled={busy}>
                {busy ? t.auth.resettingPassword : t.auth.resetPasswordButton}
              </Button>
            </form>
          )}
          <p className="mt-4 text-center text-sm">
            <Link href="/login" className="font-medium text-primary hover:underline">
              {t.auth.goToLogin}
            </Link>
          </p>
        </CardContent>
      </Card>
    </main>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense>
      <ResetPasswordForm />
    </Suspense>
  );
}
