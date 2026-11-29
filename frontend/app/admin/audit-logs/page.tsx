/**Admin audit-log viewer (Phase 15 Step 4).

Filters: action (substring), resource type, user and date
range. Each row shows the actor, the action and the
field-level old -> new values when the audit row carries
them.
*/

"use client";

import { useMemo, useState } from "react";
import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import { listAuditLogs, listUsers } from "@/lib/api/admin";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";

const PAGE_SIZE = 20;
const RESOURCE_TYPES = [
  "auth",
  "students",
  "memberships",
  "committees",
  "committee_positions",
  "committee_members",
  "events",
  "event_registrations",
  "notices",
  "news",
  "gallery_albums",
  "gallery_media",
  "users",
  "contact_messages",
  "members",
];

function changedText(details: Record<string, unknown> | null): string | null {
  if (!details || !Array.isArray(details.changed)) return null;
  const parts = (
    details.changed as { field?: string; old_value?: unknown; new_value?: unknown }[]
  ).map(
    (c) =>
      `${c.field ?? "?"}: ${JSON.stringify(c.old_value)} → ${JSON.stringify(
        c.new_value,
      )}`,
  );
  return parts.length > 0 ? parts.join("; ") : null;
}

export default function AdminAuditLogsPage() {
  const { t } = useLanguage();
  const [action, setAction] = useState("");
  const [resourceType, setResourceType] = useState("");
  const [userId, setUserId] = useState("");
  const [createdFrom, setCreatedFrom] = useState("");
  const [createdTo, setCreatedTo] = useState("");
  const [applied, setApplied] = useState({
    action: "",
    resourceType: "",
    userId: "",
    createdFrom: "",
    createdTo: "",
  });
  const [page, setPage] = useState(0);
  const [refresh, setRefresh] = useState(0);

  const params = useMemo(
    () => ({
      action: applied.action.trim() || undefined,
      resource_type: applied.resourceType || undefined,
      user_id: applied.userId || undefined,
      created_from: applied.createdFrom || undefined,
      created_to: applied.createdTo
        ? `${applied.createdTo}T23:59:59+06:00`
        : undefined,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }),
    [applied, page],
  );
  const key = useMemo(
    () => JSON.stringify({ ...params, refresh }),
    [params, refresh],
  );
  const { data, failed, retry } = useApi(() => listAuditLogs(params), key);
  const users = useApi(() => listUsers({ limit: 50 }), "audit-users");

  const totalPages =
    data === null ? 0 : Math.max(1, Math.ceil(data.total / PAGE_SIZE));

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-2xl font-bold">{t.admin.auditLogsTitle}</h2>

      <Card>
        <CardContent className="flex flex-col gap-3 px-4 py-4">
          <input
            value={action}
            onChange={(e) => setAction(e.target.value)}
            placeholder={t.admin.action}
            className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
          />
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <select
              value={resourceType}
              onChange={(e) => setResourceType(e.target.value)}
              className="h-11 rounded-md border border-line bg-white px-3 text-base"
            >
              <option value="">{t.admin.resourceType}</option>
              {RESOURCE_TYPES.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
            <select
              value={userId}
              onChange={(e) => setUserId(e.target.value)}
              className="h-11 rounded-md border border-line bg-white px-3 text-base"
            >
              <option value="">{t.admin.users}</option>
              {(users.data?.items ?? []).map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name} ({u.email})
                </option>
              ))}
            </select>
            <label className="flex flex-col gap-1 text-sm">
              {t.admin.dateFrom}
              <input
                type="date"
                value={createdFrom}
                onChange={(e) => setCreatedFrom(e.target.value)}
                className="h-11 rounded-md border border-line bg-white px-3 text-base"
              />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              {t.admin.dateTo}
              <input
                type="date"
                value={createdTo}
                onChange={(e) => setCreatedTo(e.target.value)}
                className="h-11 rounded-md border border-line bg-white px-3 text-base"
              />
            </label>
          </div>
          <div className="flex gap-2">
            <Button
              onClick={() => {
                setApplied({
                  action,
                  resourceType,
                  userId,
                  createdFrom,
                  createdTo,
                });
                setPage(0);
                setRefresh((n) => n + 1);
              }}
            >
              {t.admin.search}
            </Button>
            <Button
              variant="outline"
              onClick={() => {
                setAction("");
                setResourceType("");
                setUserId("");
                setCreatedFrom("");
                setCreatedTo("");
                setApplied({
                  action: "",
                  resourceType: "",
                  userId: "",
                  createdFrom: "",
                  createdTo: "",
                });
                setPage(0);
                setRefresh((n) => n + 1);
              }}
            >
              {t.admin.clearFilters}
            </Button>
          </div>
        </CardContent>
      </Card>

      {failed ? (
        <ErrorState onRetry={retry} />
      ) : data === null ? (
        <LoadingState />
      ) : data.items.length === 0 ? (
        <EmptyState message={t.admin.noAuditLogs} />
      ) : (
        <div className="flex flex-col gap-3">
          {data.items.map((row) => {
            const changed = changedText(row.details);
            return (
              <Card key={row.id}>
                <CardContent className="flex flex-col gap-1 px-4 py-4">
                  <p className="text-sm font-semibold">{row.action}</p>
                  <p className="text-sm text-muted">
                    {row.user ?? "—"} · {row.resource_type ?? "—"}
                    {row.created_at
                      ? ` · ${new Date(row.created_at).toLocaleString()}`
                      : ""}
                  </p>
                  {changed ? (
                    <p className="text-sm break-words">{changed}</p>
                  ) : null}
                </CardContent>
              </Card>
            );
          })}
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
