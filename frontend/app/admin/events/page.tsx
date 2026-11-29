/**Admin events page (Phase 15 Step 3).

Status filter + search, create/edit in a modal, the
publishing lifecycle as buttons (draft → published →
ongoing → completed, cancel anytime), and delete for
drafts only.
*/

"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth/auth-context";
import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import { ApiError } from "@/lib/api/client";
import {
  createEvent,
  deleteEvent,
  listEvents,
  updateEvent,
  type AdminEvent,
  type EventFormValues,
} from "@/lib/api/events";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";
import { Modal } from "@/components/admin/Modal";
import { EventForm } from "@/components/admin/EventForm";

const PAGE_SIZE = 20;
const STATUSES = ["draft", "published", "ongoing", "completed", "cancelled"];

const NEXT_STATUSES: Record<string, { status: string; labelKey: string }[]> = {
  draft: [
    { status: "published", labelKey: "publish" },
    { status: "cancelled", labelKey: "cancelEvent" },
  ],
  published: [
    { status: "ongoing", labelKey: "startEvent" },
    { status: "completed", labelKey: "completeEvent" },
    { status: "cancelled", labelKey: "cancelEvent" },
  ],
  ongoing: [
    { status: "completed", labelKey: "completeEvent" },
    { status: "cancelled", labelKey: "cancelEvent" },
  ],
  completed: [],
  cancelled: [],
};

export default function AdminEventsPage() {
  const { t, language } = useLanguage();
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [formEvent, setFormEvent] = useState<AdminEvent | null | undefined>(
    undefined,
  );
  const [deleteTarget, setDeleteTarget] = useState<AdminEvent | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const params = useMemo(
    () => ({
      q: q.trim() || undefined,
      status: status || undefined,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }),
    [q, status, page],
  );
  const key = useMemo(
    () => JSON.stringify({ ...params, refresh }),
    [params, refresh],
  );
  const { data, failed, retry } = useApi(() => listEvents(params), key);

  const canCreate = user?.permissions.includes("events.create") ?? false;
  const canEdit = user?.permissions.includes("events.edit") ?? false;
  const totalPages =
    data === null ? 0 : Math.max(1, Math.ceil(data.total / PAGE_SIZE));

  async function handleSave(values: EventFormValues) {
    if (formEvent === undefined) return;
    if (formEvent === null) {
      await createEvent(values);
    } else {
      await updateEvent(formEvent.id, values);
    }
    setFormEvent(undefined);
    setRefresh((n) => n + 1);
  }

  async function handleStatus(event: AdminEvent, next: string) {
    setError("");
    setBusy(true);
    try {
      await updateEvent(event.id, { status: next });
      setRefresh((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete() {
    if (deleteTarget === null) return;
    setBusy(true);
    try {
      await deleteEvent(deleteTarget.id);
      setDeleteTarget(null);
      setRefresh((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="flex-1 text-2xl font-bold">{t.admin.eventsTitle}</h2>
        {canCreate ? (
          <Button onClick={() => setFormEvent(null)}>
            {t.admin.createEvent}
          </Button>
        ) : null}
      </div>
      {error ? (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
          {error}
        </p>
      ) : null}

      <Card>
        <CardContent className="flex flex-col gap-3 px-4 py-4">
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(0);
            }}
            placeholder={t.admin.searchPlaceholder}
            className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
          />
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => {
                setStatus("");
                setPage(0);
              }}
              className={`rounded-full px-3 py-1.5 text-sm font-medium ${
                status === ""
                  ? "bg-navy text-white"
                  : "border border-line bg-white"
              }`}
            >
              {t.admin.all}
            </button>
            {STATUSES.map((s) => (
              <button
                key={s}
                onClick={() => {
                  setStatus(s);
                  setPage(0);
                }}
                className={`rounded-full px-3 py-1.5 text-sm font-medium ${
                  status === s
                    ? "bg-navy text-white"
                    : "border border-line bg-white"
                }`}
              >
                {t.admin[s as keyof typeof t.admin] as string}
              </button>
            ))}
          </div>
        </CardContent>
      </Card>

      {failed ? (
        <ErrorState onRetry={retry} />
      ) : data === null ? (
        <LoadingState />
      ) : data.items.length === 0 ? (
        <EmptyState message={t.admin.noEvents} />
      ) : (
        <div className="flex flex-col gap-3">
          {data.items.map((row) => (
            <Card key={row.id}>
              <CardContent className="flex flex-col gap-2 px-4 py-4">
                <Link
                  href={`/admin/events/${row.id}`}
                  className="font-semibold text-navy underline"
                >
                  {language === "bn" && row.title_bn ? row.title_bn : row.title}
                </Link>
                <p className="text-sm text-muted">
                  {new Date(row.event_date).toLocaleString()} · {row.status} ·{" "}
                  {row.registrations_count} {t.admin.participants}
                  {row.max_participants !== null
                    ? ` / ${row.max_participants} ${t.admin.seats}`
                    : ""}
                  {row.location ? ` · ${row.location}` : ""}
                </p>
                {canEdit ? (
                  <div className="flex flex-wrap gap-2">
                    {(NEXT_STATUSES[row.status] ?? []).map((next) => (
                      <Button
                        key={next.status}
                        variant="outline"
                        disabled={busy}
                        onClick={() => void handleStatus(row, next.status)}
                      >
                        {t.admin[next.labelKey as keyof typeof t.admin] as string}
                      </Button>
                    ))}
                    <Button
                      variant="outline"
                      onClick={() => setFormEvent(row)}
                    >
                      {t.admin.editEvent}
                    </Button>
                    {row.status === "draft" ? (
                      <Button
                        variant="outline"
                        onClick={() => setDeleteTarget(row)}
                      >
                        {t.admin.deleteEvent}
                      </Button>
                    ) : null}
                  </div>
                ) : null}
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {data !== null && data.total > 0 ? (
        <div className="flex items-center justify-between gap-2 text-sm">
          <span>
            {t.admin.showing} {page * PAGE_SIZE + 1}–
            {Math.min((page + 1) * PAGE_SIZE, data.total)} {t.admin.of}{" "}
            {data.total}
          </span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              disabled={page === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
            >
              {t.admin.previous}
            </Button>
            <Button
              variant="outline"
              disabled={page + 1 >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              {t.admin.next}
            </Button>
          </div>
        </div>
      ) : null}

      {formEvent !== undefined ? (
        <Modal
          title={formEvent === null ? t.admin.createEvent : t.admin.editEvent}
          onClose={() => setFormEvent(undefined)}
        >
          <EventForm
            event={formEvent}
            onSave={handleSave}
            onCancel={() => setFormEvent(undefined)}
          />
        </Modal>
      ) : null}

      {deleteTarget !== null ? (
        <Modal title={t.admin.deleteEvent} onClose={() => setDeleteTarget(null)}>
          <p className="text-sm">{t.admin.deleteEventConfirm}</p>
          <p className="mt-2 text-sm font-medium">{deleteTarget.title}</p>
          <div className="mt-4 flex gap-2">
            <Button disabled={busy} onClick={() => void handleDelete()}>
              {t.admin.deleteEvent}
            </Button>
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>
              {t.admin.cancel}
            </Button>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}
