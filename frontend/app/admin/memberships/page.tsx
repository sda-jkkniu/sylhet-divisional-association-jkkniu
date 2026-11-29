/**Admin memberships page (Phase 15 Step 2).

Status filter + search over the Phase 11 list endpoint,
with a status badge and a link to each application's
detail page.
*/

"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth/auth-context";
import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import {
  expireOverdueMemberships,
  listMemberships,
} from "@/lib/api/memberships";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";

const PAGE_SIZE = 20;
const STATUSES = [
  "pending",
  "under_review",
  "active",
  "rejected",
  "expired",
  "suspended",
];

export default function AdminMembershipsPage() {
  const { t } = useLanguage();
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [notice, setNotice] = useState("");
  const params = useMemo(
    () => ({
      q: q.trim() || undefined,
      status: status || undefined,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }),
    [q, status, page],
  );
  const key = useMemo(() => JSON.stringify({ ...params, refresh }), [params, refresh]);
  const { data, failed, retry } = useApi(
    () => listMemberships(params),
    key,
  );
  const canReview = user?.permissions.includes("memberships.review") ?? false;

  const totalPages =
    data === null ? 0 : Math.max(1, Math.ceil(data.total / PAGE_SIZE));

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="flex-1 text-2xl font-bold">{t.admin.membershipsTitle}</h2>
        {canReview ? (
          <Button
            variant="outline"
            onClick={async () => {
              const result = await expireOverdueMemberships();
              setNotice(`${t.admin.expireOverdue}: ${result.expired}`);
              setRefresh((n) => n + 1);
            }}
          >
            {t.admin.expireOverdue}
          </Button>
        ) : null}
      </div>
      {notice ? (
        <p className="rounded-md bg-green-light px-3 py-2 text-sm font-medium text-green">
          {notice}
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
                {s}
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
        <EmptyState message={t.admin.noMemberships} />
      ) : (
        <Card>
          <CardContent className="px-0 py-0">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] text-left text-sm">
                <thead>
                  <tr className="border-b border-line text-muted">
                    <th className="px-4 py-3 font-medium">{t.admin.fullName}</th>
                    <th className="px-4 py-3 font-medium">{t.admin.applicationId}</th>
                    <th className="px-4 py-3 font-medium">{t.admin.membershipId}</th>
                    <th className="px-4 py-3 font-medium">{t.admin.status}</th>
                    <th className="px-4 py-3 font-medium">{t.admin.appliedOn}</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((row) => (
                    <tr key={row.id} className="border-b border-line last:border-0">
                      <td className="px-4 py-3">
                        <Link
                          href={`/admin/memberships/${row.id}`}
                          className="font-medium text-navy underline"
                        >
                          {row.student.full_name}
                        </Link>
                        <p className="text-xs text-muted">
                          {row.student.university_student_id ?? ""}
                        </p>
                      </td>
                      <td className="px-4 py-3">{row.application_id}</td>
                      <td className="px-4 py-3">
                        {row.membership_number ?? "—"}
                      </td>
                      <td className="px-4 py-3">{row.status}</td>
                      <td className="px-4 py-3">
                        {new Date(row.applied_at).toLocaleDateString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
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
