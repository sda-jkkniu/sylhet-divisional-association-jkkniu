"use client";

import { useState } from "react";

import Link from "next/link";
import { useLanguage } from "@/lib/i18n/language-context";
import {
  cancelMyRegistration,
  getMyRegistrations,
  type MyRegistration,
} from "@/lib/api/member";
import { ApiError } from "@/lib/api/client";
import { useApi } from "@/lib/api/use-api";
import { formatDate } from "@/lib/utils/format";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/states";
import { Button } from "@/components/ui/button";

// Phase 16 Step 2 — the Member's own event registrations
// (GET /members/me/registrations), with cancel via the
// self-service endpoint. This page was missing even though the
// Member menu linked to it; the Register / Cancel buttons on
// /events/[id] share the same state.

const STATUS_KEYS = {
  registered: "registered",
  attended: "attended",
  cancelled: "cancelled",
} as const;

export default function Page() {
  const { language, t } = useLanguage();
  const { data, failed, retry } = useApi(() => getMyRegistrations());
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleCancel(reg: MyRegistration) {
    if (!window.confirm(t.admin.cancelConfirm)) return;
    setBusyId(reg.id);
    setError(null);
    try {
      await cancelMyRegistration(reg.event.id);
      retry();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : t.common.loadError,
      );
    } finally {
      setBusyId(null);
    }
  }

  if (data === null && !failed) return <LoadingState />;
  if (failed) return <ErrorState onRetry={retry} />;
  const items = data?.items ?? [];

  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-10 md:px-6">
      <h1 className="text-2xl font-bold text-navy">{t.admin.myEventsTitle}</h1>
      {error ? (
        <p className="mt-3 text-sm font-semibold text-red-700">{error}</p>
      ) : null}
      {items.length === 0 ? (
        <EmptyState message={t.admin.noRegistrations} />
      ) : (
        <ul className="mt-6 space-y-4">
          {items.map((reg) => {
            const statusKey =
              STATUS_KEYS[reg.status as keyof typeof STATUS_KEYS];
            return (
              <li
                key={reg.id}
                className="rounded-lg border border-navy/15 bg-white p-5 shadow-sm"
              >
                <Link
                  href={`/events/${reg.event.id}`}
                  className="text-base font-semibold text-navy hover:underline"
                >
                  {language === "bn" && reg.event.title_bn
                    ? reg.event.title_bn
                    : reg.event.title}
                </Link>
                <p className="mt-1 text-sm text-ink">
                  {t.admin.eventDate}: {formatDate(reg.event.event_date, language)}
                  {reg.event.location ? ` · ${reg.event.location}` : ""}
                </p>
                <p className="mt-1 text-sm font-semibold text-green">
                  {statusKey ? t.admin[statusKey] : reg.status}
                </p>
                {reg.status === "registered" ? (
                  <Button
                    variant="outline"
                    size="sm"
                    className="mt-3"
                    onClick={() => handleCancel(reg)}
                    disabled={busyId === reg.id}
                  >
                    {t.admin.cancelRegistration}
                  </Button>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
    </main>
  );
}
