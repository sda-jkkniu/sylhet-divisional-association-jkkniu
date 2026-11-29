/**Public application-status page (Phase 16 Step 1).

Enter an application number (e.g. SDA-2026-0001) to see
the current status and the review outcome. No login; the
endpoint returns no student details.
*/

"use client";

import { useState, type FormEvent } from "react";
import { useLanguage } from "@/lib/i18n/language-context";
import { ApiError } from "@/lib/api/client";
import {
  getApplicationStatus,
  type ApplicationStatus,
} from "@/lib/api/memberships";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { formatDate } from "@/lib/utils/format";

const STATUS_KEYS = {
  pending: "pending",
  under_review: "underReview",
  active: "active",
  rejected: "rejected",
  expired: "expired",
  suspended: "suspended",
} as const;

export default function MembershipStatusPage() {
  const { t, language } = useLanguage();
  const f = t.applyStatus;
  const [applicationId, setApplicationId] = useState("");
  const [result, setResult] = useState<ApplicationStatus | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleCheck(event: FormEvent) {
    event.preventDefault();
    setError("");
    setResult(null);
    const value = applicationId.trim();
    if (!value) {
      setError(f.notFound);
      return;
    }
    setBusy(true);
    try {
      const response = await getApplicationStatus(value);
      setResult(response);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setError(f.notFound);
      } else {
        setError(err instanceof ApiError ? err.message : t.common.loadError);
      }
    } finally {
      setBusy(false);
    }
  }

  const statusKey =
    result === null
      ? null
      : (STATUS_KEYS[result.status as keyof typeof STATUS_KEYS] ?? null);
  const statusLabel =
    statusKey !== null ? (f[statusKey] as string) : result?.status;

  return (
    <main className="mx-auto w-full max-w-2xl flex-1 px-4 py-10 md:px-6">
      <h1 className="text-3xl font-bold text-navy">{f.title}</h1>
      <p className="mt-2 text-base text-muted">{f.intro}</p>

      <Card className="mt-6">
        <CardContent className="px-4 py-6">
          <form onSubmit={handleCheck} className="flex flex-col gap-4">
            {error ? (
              <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
                {error}
              </p>
            ) : null}
            <label className="flex flex-col gap-1.5">
              <span className="text-sm font-medium">
                {f.applicationNumber} *
              </span>
              <input
                value={applicationId}
                onChange={(e) => setApplicationId(e.target.value)}
                className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
                maxLength={50}
                placeholder="SDA-2026-0001"
              />
            </label>
            <div>
              <Button type="submit" disabled={busy}>
                {busy ? f.checking : f.check}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {result !== null ? (
        <Card className="mt-4">
          <CardContent className="flex flex-col gap-2 px-4 py-6 text-sm">
            <p className="text-base font-semibold">
              {f.applicationNumber}: {result.application_id}
            </p>
            <p>
              <strong>{f.status}:</strong> {statusLabel}
            </p>
            {result.membership_number ? (
              <p>
                <strong>{f.membershipNumber}:</strong>{" "}
                {result.membership_number}
              </p>
            ) : null}
            <p>
              <strong>{f.appliedAt}:</strong>{" "}
              {formatDate(result.applied_at, language)}
            </p>
            {result.reviewed_at ? (
              <p>
                <strong>{f.reviewedAt}:</strong>{" "}
                {formatDate(result.reviewed_at, language)}
              </p>
            ) : null}
            {result.valid_from ? (
              <p>
                <strong>{f.validFrom}:</strong>{" "}
                {formatDate(result.valid_from, language)}
              </p>
            ) : null}
            {result.valid_until ? (
              <p>
                <strong>{f.validUntil}:</strong>{" "}
                {formatDate(result.valid_until, language)}
              </p>
            ) : null}
            {result.rejection_reason ? (
              <p>
                <strong>{f.rejectionReason}:</strong>{" "}
                {result.rejection_reason}
              </p>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
    </main>
  );
}
