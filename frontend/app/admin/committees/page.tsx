/**Admin committees page (Phase 15 Step 3).

Type / current filters, create/edit in a modal, delete
(guarded by the API: current or non-empty committees get
409), and a link to each committee's detail page where
positions and members are managed.
*/

"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth/auth-context";
import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import {
  createCommittee,
  deleteCommittee,
  listCommittees,
  updateCommittee,
  type Committee,
  type CommitteeFormValues,
} from "@/lib/api/committees";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";
import { Modal } from "@/components/admin/Modal";
import { CommitteeForm } from "@/components/admin/CommitteeForm";

const PAGE_SIZE = 20;

export default function AdminCommitteesPage() {
  const { t, language } = useLanguage();
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [currentOnly, setCurrentOnly] = useState(false);
  const [page, setPage] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [formCommittee, setFormCommittee] = useState<
    Committee | null | undefined
  >(undefined);
  const [deleteTarget, setDeleteTarget] = useState<Committee | null>(null);
  const [busy, setBusy] = useState(false);

  const params = useMemo(
    () => ({
      q: q.trim() || undefined,
      committee_type: type || undefined,
      is_current: currentOnly ? true : undefined,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }),
    [q, type, currentOnly, page],
  );
  const key = useMemo(
    () => JSON.stringify({ ...params, refresh }),
    [params, refresh],
  );
  const { data, failed, retry } = useApi(
    () => listCommittees(params),
    key,
  );

  const canManage = user?.permissions.includes("committees.manage") ?? false;
  const totalPages =
    data === null ? 0 : Math.max(1, Math.ceil(data.total / PAGE_SIZE));

  async function handleSave(values: CommitteeFormValues) {
    if (formCommittee === undefined) return;
    if (formCommittee === null) {
      await createCommittee(values);
    } else {
      await updateCommittee(formCommittee.id, values);
    }
    setFormCommittee(undefined);
    setRefresh((n) => n + 1);
  }

  async function handleDelete() {
    if (deleteTarget === null) return;
    setBusy(true);
    try {
      await deleteCommittee(deleteTarget.id);
      setDeleteTarget(null);
      setRefresh((n) => n + 1);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="flex-1 text-2xl font-bold">{t.admin.committeesTitle}</h2>
        {canManage ? (
          <Button onClick={() => setFormCommittee(null)}>
            {t.admin.createCommittee}
          </Button>
        ) : null}
      </div>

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
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={type}
              onChange={(e) => {
                setType(e.target.value);
                setPage(0);
              }}
              className="h-11 rounded-md border border-line bg-white px-3 text-base"
            >
              <option value="">{t.admin.committeeType}</option>
              <option value="executive">{t.admin.executive}</option>
              <option value="advisory">{t.admin.advisory}</option>
              <option value="other">{t.admin.otherType}</option>
            </select>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={currentOnly}
                onChange={(e) => {
                  setCurrentOnly(e.target.checked);
                  setPage(0);
                }}
                className="h-5 w-5"
              />
              {t.admin.currentBadge}
            </label>
          </div>
        </CardContent>
      </Card>

      {failed ? (
        <ErrorState onRetry={retry} />
      ) : data === null ? (
        <LoadingState />
      ) : data.items.length === 0 ? (
        <EmptyState message={t.admin.noCommittees} />
      ) : (
        <div className="flex flex-col gap-3">
          {data.items.map((row) => (
            <Card key={row.id}>
              <CardContent className="flex flex-col gap-2 px-4 py-4">
                <div className="flex flex-wrap items-start gap-2">
                  <Link
                    href={`/admin/committees/${row.id}`}
                    className="flex-1 font-semibold text-navy underline"
                  >
                    {language === "bn" && row.name_bn ? row.name_bn : row.name}
                  </Link>
                  {row.is_current ? (
                    <span className="rounded-full bg-green-light px-2.5 py-1 text-xs font-medium text-green">
                      {t.admin.currentBadge}
                    </span>
                  ) : null}
                </div>
                <p className="text-sm text-muted">
                  {row.committee_type} · {row.term_start} → {row.term_end} ·{" "}
                  {row.positions_count} {t.admin.positions} ·{" "}
                  {row.members_count} {t.admin.members}
                </p>
                {canManage ? (
                  <div className="flex gap-3 text-sm">
                    <button
                      onClick={() => setFormCommittee(row)}
                      className="font-medium text-navy underline"
                    >
                      {t.admin.editCommittee}
                    </button>
                    <button
                      onClick={() => setDeleteTarget(row)}
                      className="font-medium text-error underline"
                    >
                      {t.admin.deleteCommittee}
                    </button>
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

      {formCommittee !== undefined ? (
        <Modal
          title={
            formCommittee === null
              ? t.admin.createCommittee
              : t.admin.editCommittee
          }
          onClose={() => setFormCommittee(undefined)}
        >
          <CommitteeForm
            committee={formCommittee}
            onSave={handleSave}
            onCancel={() => setFormCommittee(undefined)}
          />
        </Modal>
      ) : null}

      {deleteTarget !== null ? (
        <Modal
          title={t.admin.deleteCommittee}
          onClose={() => setDeleteTarget(null)}
        >
          <p className="text-sm">{t.admin.deleteCommitteeConfirm}</p>
          <p className="mt-2 text-sm font-medium">{deleteTarget.name}</p>
          <div className="mt-4 flex gap-2">
            <Button disabled={busy} onClick={() => void handleDelete()}>
              {t.admin.deleteCommittee}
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
