/**Admin contact-message inbox (Phase 15 Step 4).

Messages from the public Contact Us form, with status
filter + search. Each message can be marked read or
resolved; the full text is shown on the card.
*/

"use client";

import { useMemo, useState } from "react";
import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import { ApiError } from "@/lib/api/client";
import {
  listContactMessages,
  updateContactMessage,
  type ContactMessage,
} from "@/lib/api/admin";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";

const PAGE_SIZE = 20;
const STATUSES = ["unread", "read", "resolved"];

export default function AdminMessagesPage() {
  const { t } = useLanguage();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(0);
  const [refresh, setRefresh] = useState(0);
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
  const { data, failed, retry } = useApi(() => listContactMessages(params), key);

  const totalPages =
    data === null ? 0 : Math.max(1, Math.ceil(data.total / PAGE_SIZE));

  async function handleStatus(message: ContactMessage, next: string) {
    setError("");
    setBusy(true);
    try {
      await updateContactMessage(message.id, next);
      setRefresh((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-2xl font-bold">{t.admin.messagesTitle}</h2>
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
        <EmptyState message={t.admin.noMessages} />
      ) : (
        <div className="flex flex-col gap-3">
          {data.items.map((row) => (
            <Card key={row.id}>
              <CardContent className="flex flex-col gap-2 px-4 py-4">
                <p className="font-semibold">
                  {row.subject ?? t.admin.messagesTitle}
                </p>
                <p className="text-sm text-muted">
                  {t.admin.sender}: {row.name} ({row.email}) · {row.status}
                  {row.created_at
                    ? ` · ${new Date(row.created_at).toLocaleString()}`
                    : ""}
                </p>
                <p className="text-sm whitespace-pre-wrap">{row.message}</p>
                <div className="flex flex-wrap gap-2">
                  {row.status === "unread" ? (
                    <Button
                      variant="outline"
                      disabled={busy}
                      onClick={() => void handleStatus(row, "read")}
                    >
                      {t.admin.markRead}
                    </Button>
                  ) : null}
                  {row.status !== "resolved" ? (
                    <Button
                      variant="outline"
                      disabled={busy}
                      onClick={() => void handleStatus(row, "resolved")}
                    >
                      {t.admin.markResolved}
                    </Button>
                  ) : null}
                </div>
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
    </div>
  );
}
