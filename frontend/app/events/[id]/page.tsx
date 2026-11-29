"use client";

import { Suspense, useState } from "react";

import { useParams } from "next/navigation";
import Link from "next/link";
import { CalendarDays } from "lucide-react";
import { useLanguage } from "@/lib/i18n/language-context";
import { useAuth } from "@/lib/auth/auth-context";
import { getEvent } from "@/lib/api/public";
import { ApiError } from "@/lib/api/client";
import {
  cancelMyRegistration,
  getMyRegistrations,
  registerForEvent,
  type MyRegistration,
} from "@/lib/api/member";
import { useApi } from "@/lib/api/use-api";
import { formatDate } from "@/lib/utils/format";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/states";
import { Button } from "@/components/ui/button";

// Phase 16 Step 2 — real event detail from /api/v1/public/events/{id}
// plus self-service Register / Cancel for a logged-in member
// (Phase 13 Step 2 endpoints, synced with /my-events).

const REGISTER_ERROR_KEYS: Record<string, string> = {
  "This event is full.": "seatsFull",
  "Registration is closed for this event.": "registrationClosed",
  "The event has already ended.": "eventEnded",
  "Registration is only open for published or ongoing events.":
    "notOpenYet",
  "This student is already registered for the event.": "alreadyRegistered",
  "An inactive student cannot register for an event.": "inactiveStudent",
  "Your account is not linked to a student record.": "notLinked",
  "An attended registration cannot be cancelled.": "attendedCannotCancel",
  "No active registration found.": "alreadyRegistered",
};

function DetailContent() {
  const params = useParams<{ id: string }>();
  const { language, t } = useLanguage();
  const { user, loading: authLoading } = useAuth();
  const { data, failed, retry } = useApi(() => getEvent(params.id), params.id);
  const {
    data: myRegs,
    retry: retryMyRegs,
  } = useApi(
    () =>
      user
        ? getMyRegistrations()
        : Promise.resolve({ items: [] as MyRegistration[] }),
    user?.id ?? "anon",
  );
  const myReg =
    myRegs?.items.find(
      (r) => r.event.id === params.id && r.status !== "cancelled",
    ) ?? null;
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function friendlyError(err: unknown): string {
    if (err instanceof ApiError) {
      const key = REGISTER_ERROR_KEYS[err.message];
      if (key) {
        return t.eventRegistration[key as keyof typeof t.eventRegistration];
      }
      return err.message;
    }
    return t.common.loadError;
  }

  async function handleRegister() {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await registerForEvent(params.id);
      setNotice(t.eventRegistration.registeredNow);
      retryMyRegs();
      retry();
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleCancel() {
    if (!window.confirm(t.admin.cancelConfirm)) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await cancelMyRegistration(params.id);
      setNotice(t.eventRegistration.cancelledNow);
      retryMyRegs();
      retry();
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setBusy(false);
    }
  }

  const seatsLeft =
    data && data.max_participants != null
      ? data.max_participants - (data.registrations_count ?? 0)
      : null;
  const seatsFull = seatsLeft !== null && seatsLeft <= 0;
  const registerable =
    data &&
    (data.status === "published" || data.status === "ongoing") &&
    data.registration_open !== false &&
    !seatsFull;

  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-10 md:px-6">
      <Link href="/events">
        <Button variant="ghost" size="sm">
          ← {t.pages.events.title}
        </Button>
      </Link>
      {data === null && !failed ? (
        <LoadingState />
      ) : failed ? (
        <ErrorState onRetry={retry} />
      ) : data === null ? (
        <EmptyState message={t.common.empty} />
      ) : (
        <>
          <h1 className="mt-4 text-3xl font-bold leading-snug text-navy">
            {language === "bn" && data.title_bn ? data.title_bn : data.title}
          </h1>
          <p className="mt-2 flex items-center gap-2 text-sm font-semibold text-green">
            <CalendarDays className="h-4 w-4" />
            {formatDate(data.event_date, language)}
            {data.location ? ` · ${data.location}` : ""}
          </p>
          {data.max_participants != null ? (
            <p className="mt-2 text-sm text-ink">
              {t.eventRegistration.registeredCount}:{" "}
              {data.registrations_count ?? 0} / {data.max_participants}
              {seatsLeft !== null
                ? ` · ${t.eventRegistration.seatsLeft}: ${Math.max(seatsLeft, 0)}`
                : ""}
            </p>
          ) : null}
          {data.description ? (
            <p className="mt-6 whitespace-pre-line text-base leading-relaxed text-ink">
              {data.description}
            </p>
          ) : null}

          <section className="mt-8 rounded-lg border border-navy/15 bg-white p-5 shadow-sm">
            {authLoading ? (
              <LoadingState />
            ) : !user ? (
              <>
                <p className="text-sm text-ink">
                  {t.eventRegistration.loginToRegister}
                </p>
                <Link href="/login" className="mt-3 inline-block">
                  <Button>{t.login}</Button>
                </Link>
              </>
            ) : myReg?.status === "attended" ? (
              <p className="text-sm font-semibold text-green">
                {t.eventRegistration.youAttended}
              </p>
            ) : myReg ? (
              <>
                <p className="text-sm font-semibold text-green">
                  {t.eventRegistration.youAreRegistered}
                </p>
                <Button
                  variant="outline"
                  className="mt-3"
                  onClick={handleCancel}
                  disabled={busy}
                >
                  {busy
                    ? t.eventRegistration.cancelling
                    : t.eventRegistration.cancel}
                </Button>
              </>
            ) : (
              <>
                <Button
                  onClick={handleRegister}
                  disabled={busy || !registerable}
                >
                  {busy
                    ? t.eventRegistration.registering
                    : t.eventRegistration.register}
                </Button>
                {!registerable ? (
                  <p className="mt-3 text-sm text-ink">
                    {seatsFull
                      ? t.eventRegistration.seatsFull
                      : data.registration_open === false
                        ? t.eventRegistration.registrationClosed
                        : t.eventRegistration.notOpenYet}
                  </p>
                ) : null}
              </>
            )}
            {notice ? (
              <p className="mt-3 text-sm font-semibold text-green">{notice}</p>
            ) : null}
            {error ? (
              <p className="mt-3 text-sm font-semibold text-red-700">
                {error}
              </p>
            ) : null}
          </section>
        </>
      )}
    </main>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<LoadingState />}>
      <DetailContent />
    </Suspense>
  );
}
