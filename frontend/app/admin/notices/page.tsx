/**Admin notices page (Phase 15 Step 4).

Status filter chips + search, create/edit in a modal, the
publishing lifecycle (draft -> published -> archived), pin
toggle, delete for drafts and archived notices, and a PDF
attachment upload (max 10 MB).
*/

"use client";

import { useMemo, useRef, useState } from "react";
import { useAuth } from "@/lib/auth/auth-context";
import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import { API_URL, ApiError } from "@/lib/api/client";
import {
  createNotice,
  deleteNotice,
  listNotices,
  updateNotice,
  uploadNoticePdf,
  type AdminNotice,
  type NoticeFormValues,
} from "@/lib/api/notices";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";
import { Modal } from "@/components/admin/Modal";
import { NoticeForm } from "@/components/admin/NoticeForm";

const PAGE_SIZE = 20;
const STATUSES = ["draft", "published", "archived"];

const NEXT_STATUSES: Record<string, { status: string; labelKey: string }[]> = {
  draft: [
    { status: "published", labelKey: "publish" },
    { status: "archived", labelKey: "archive" },
  ],
  published: [{ status: "archived", labelKey: "archive" }],
  archived: [],
};

export default function AdminNoticesPage() {
  const { t, language } = useLanguage();
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [formNotice, setFormNotice] = useState<AdminNotice | null | undefined>(
    undefined,
  );
  const [deleteTarget, setDeleteTarget] = useState<AdminNotice | null>(null);
  const [pdfTarget, setPdfTarget] = useState<AdminNotice | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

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
  const { data, failed, retry } = useApi(() => listNotices(params), key);

  const canCreate = user?.permissions.includes("notices.create") ?? false;
  const canEdit = user?.permissions.includes("notices.edit") ?? false;
  const totalPages =
    data === null ? 0 : Math.max(1, Math.ceil(data.total / PAGE_SIZE));

  async function handleSave(values: NoticeFormValues) {
    if (formNotice === undefined) return;
    if (formNotice === null) {
      await createNotice(values);
    } else {
      await updateNotice(formNotice.id, values);
    }
    setFormNotice(undefined);
    setRefresh((n) => n + 1);
  }

  async function handleStatus(notice: AdminNotice, next: string) {
    setError("");
    setBusy(true);
    try {
      await updateNotice(notice.id, { status: next });
      setRefresh((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  async function handlePin(notice: AdminNotice) {
    setError("");
    setBusy(true);
    try {
      await updateNotice(notice.id, { is_pinned: !notice.is_pinned });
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
      await deleteNotice(deleteTarget.id);
      setDeleteTarget(null);
      setRefresh((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  async function handlePdfUpload() {
    const file = fileRef.current?.files?.[0];
    if (!file || pdfTarget === null) return;
    setError("");
    setBusy(true);
    try {
      await uploadNoticePdf(pdfTarget.id, file);
      setPdfTarget(null);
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
        <h2 className="flex-1 text-2xl font-bold">{t.admin.noticesTitle}</h2>
        {canCreate ? (
          <Button onClick={() => setFormNotice(null)}>
            {t.admin.createNotice}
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
        <EmptyState message={t.admin.noNotices} />
      ) : (
        <div className="flex flex-col gap-3">
          {data.items.map((row) => (
            <Card key={row.id}>
              <CardContent className="flex flex-col gap-2 px-4 py-4">
                <p className="font-semibold">
                  {language === "bn" && row.title_bn ? row.title_bn : row.title}
                </p>
                <p className="text-sm text-muted">
                  {row.status}
                  {row.is_pinned ? ` · ${t.admin.pinned}` : ""}
                  {row.category ? ` · ${row.category}` : ""}
                  {row.pdf_url ? ` · ${t.admin.pdfAttached}` : ""}
                </p>
                {row.pdf_url ? (
                  <a
                    href={`${API_URL}${row.pdf_url}`}
                    target="_blank"
                    rel="noreferrer"
                    className="text-sm font-medium text-navy underline"
                  >
                    {t.admin.pdfAttached}
                  </a>
                ) : null}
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
                      onClick={() => void handlePin(row)}
                      disabled={busy}
                    >
                      {row.is_pinned ? t.admin.unpin : t.admin.pinNotice}
                    </Button>
                    <Button
                      variant="outline"
                      onClick={() => setPdfTarget(row)}
                    >
                      {t.admin.uploadPdf}
                    </Button>
                    <Button
                      variant="outline"
                      onClick={() => setFormNotice(row)}
                    >
                      {t.admin.editNotice}
                    </Button>
                    {row.status !== "published" ? (
                      <Button
                        variant="outline"
                        onClick={() => setDeleteTarget(row)}
                      >
                        {t.admin.deleteNotice}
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

      {formNotice !== undefined ? (
        <Modal
          title={
            formNotice === null ? t.admin.createNotice : t.admin.editNotice
          }
          onClose={() => setFormNotice(undefined)}
        >
          <NoticeForm
            notice={formNotice}
            onSave={handleSave}
            onCancel={() => setFormNotice(undefined)}
          />
        </Modal>
      ) : null}

      {deleteTarget !== null ? (
        <Modal title={t.admin.deleteNotice} onClose={() => setDeleteTarget(null)}>
          <p className="text-sm">{t.admin.deleteNoticeConfirm}</p>
          <p className="mt-2 text-sm font-medium">{deleteTarget.title}</p>
          <div className="mt-4 flex gap-2">
            <Button disabled={busy} onClick={() => void handleDelete()}>
              {t.admin.deleteNotice}
            </Button>
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>
              {t.admin.cancel}
            </Button>
          </div>
        </Modal>
      ) : null}

      {pdfTarget !== null ? (
        <Modal title={t.admin.uploadPdf} onClose={() => setPdfTarget(null)}>
          <p className="text-sm font-medium">{pdfTarget.title}</p>
          <input
            ref={fileRef}
            type="file"
            accept="application/pdf,.pdf"
            className="mt-3 w-full text-sm"
          />
          <div className="mt-4 flex gap-2">
            <Button disabled={busy} onClick={() => void handlePdfUpload()}>
              {t.admin.uploadPdf}
            </Button>
            <Button variant="outline" onClick={() => setPdfTarget(null)}>
              {t.admin.cancel}
            </Button>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}
