"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useLanguage } from "@/lib/i18n/language-context";
import { useAuth } from "@/lib/auth/auth-context";
import { ApiError } from "@/lib/api/client";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

// Phase 9 Step 2 — change password against
// POST /api/v1/auth/change-password. Login required: without a
// session the page asks the user to log in first. On success the
// session ends (the backend revokes every refresh token) and the
// user logs in again with the new password.
export default function Page() {
  const { t } = useLanguage();
  const { user, loading, changePassword } = useAuth();
  const router = useRouter();
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (newPassword.length < 8) {
      setError(t.auth.passwordTooShort);
      return;
    }
    if (newPassword !== confirmPassword) {
      setError(t.auth.passwordMismatch);
      return;
    }
    setBusy(true);
    try {
      await changePassword(currentPassword, newPassword);
      router.replace("/login?changed=1");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setError(t.auth.currentPasswordWrong);
      } else if (err instanceof ApiError && err.status === 422) {
        setError(t.auth.passwordTooShort);
      } else {
        setError(t.auth.networkError);
      }
    } finally {
      setBusy(false);
    }
  }

  if (!loading && user === null) {
    return (
      <main className="mx-auto flex w-full max-w-md flex-1 flex-col items-center justify-center gap-4 px-4 py-10 text-center md:px-6">
        <p className="text-base text-muted">{t.auth.loginRequired}</p>
        <Link href="/login">
          <Button>{t.auth.goToLogin}</Button>
        </Link>
      </main>
    );
  }

  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-4 py-10 md:px-6">
      <Card>
        <CardHeader>
          <CardTitle className="text-2xl">
            {t.auth.changePasswordTitle}
          </CardTitle>
          <p className="text-sm text-muted">
            {t.auth.changePasswordDescription}
          </p>
          {user !== null && user.must_change_password ? (
            <p className="rounded-md bg-warning-light px-3 py-2 text-sm font-medium text-warning">
              {t.admin.mustChangePassword}
            </p>
          ) : null}
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <label className="flex flex-col gap-1.5">
              <span className="text-sm font-medium">
                {t.auth.currentPassword}
              </span>
              <input
                type="password"
                required
                autoComplete="current-password"
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
                className="h-11 rounded-md border border-line bg-white px-3 text-base"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-sm font-medium">
                {t.auth.newPassword}
              </span>
              <input
                type="password"
                required
                autoComplete="new-password"
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                className="h-11 rounded-md border border-line bg-white px-3 text-base"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-sm font-medium">
                {t.auth.confirmPassword}
              </span>
              <input
                type="password"
                required
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
                className="h-11 rounded-md border border-line bg-white px-3 text-base"
              />
            </label>
            {error ? (
              <p className="rounded-md bg-error/10 px-3 py-2 text-sm font-medium text-error" role="alert">
                {error}
              </p>
            ) : null}
            <Button type="submit" disabled={busy || loading} className="h-11">
              {busy ? t.auth.changingPassword : t.auth.changePasswordButton}
            </Button>
          </form>
        </CardContent>
      </Card>
    </main>
  );
}
