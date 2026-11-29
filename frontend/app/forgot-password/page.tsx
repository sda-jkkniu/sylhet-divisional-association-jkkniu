"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useLanguage } from "@/lib/i18n/language-context";
import { forgotPasswordApi } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

// Phase 17 Step 1 — request a password-reset link by email.
// The backend always answers the same generic message, so this
// page never reveals whether an email has an account.
export default function ForgotPasswordPage() {
  const { t } = useLanguage();
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await forgotPasswordApi(email.trim());
      setSent(true);
    } catch (err) {
      if (err instanceof ApiError && err.status === 422) {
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
          <CardTitle className="text-2xl">{t.auth.forgotPasswordTitle}</CardTitle>
          <p className="text-sm text-muted">{t.auth.forgotPasswordDescription}</p>
        </CardHeader>
        <CardContent>
          {sent ? (
            <p className="rounded-md bg-green-light px-3 py-2 text-sm font-medium text-green">
              {t.auth.forgotPasswordSent}
            </p>
          ) : (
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
              {error ? (
                <p className="rounded-md bg-red-light px-3 py-2 text-sm text-red">
                  {error}
                </p>
              ) : null}
              <Button type="submit" disabled={busy}>
                {busy ? t.auth.sendingResetLink : t.auth.sendResetLink}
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
