/**Admin news page (Phase 15 Step 4).

Status filter chips + search, create/edit in a modal, the
publishing lifecycle (draft -> published -> archived),
slug shown on each row, delete for drafts and archived
articles, and a cover-image upload.
*/

"use client";

import { useMemo, useRef, useState } from "react";
import { useAuth } from "@/lib/auth/auth-context";
import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import { API_URL, ApiError } from "@/lib/api/client";
import {
  createNews,
  deleteNews,
  listNews,
  updateNews,
  uploadNewsCover,
  type AdminNews,
  type NewsFormValues,
} from "@/lib/api/news";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";
import { Modal } from "@/components/admin/Modal";
import { NewsForm } from "@/components/admin/NewsForm";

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

export default function AdminNewsPage() {
  const { t, language } = useLanguage();
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [formArticle, setFormArticle] = useState<AdminNews | null | undefined>(
    undefined,
  );
  const [deleteTarget, setDeleteTarget] = useState<AdminNews | null>(null);
  const [coverTarget, setCoverTarget] = useState<AdminNews | null>(null);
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
  const { data, failed, retry } = useApi(() => listNews(params), key);

  const canCreate = user?.permissions.includes("news.create") ?? false;
  const canEdit = user?.permissions.includes("news.edit") ?? false;
  const totalPages =
    data === null ? 0 : Math.max(1, Math.ceil(data.total / PAGE_SIZE));

  async function handleSave(values: NewsFormValues) {
    if (formArticle === undefined) return;
    if (formArticle === null) {
      await createNews(values);
    } else {
      await updateNews(formArticle.id, values);
    }
    setFormArticle(undefined);
    setRefresh((n) => n + 1);
  }

  async function handleStatus(article: AdminNews, next: string) {
    setError("");
    setBusy(true);
    try {
      await updateNews(article.id, { status: next });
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
      await deleteNews(deleteTarget.id);
      setDeleteTarget(null);
      setRefresh((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  async function handleCoverUpload() {
    const file = fileRef.current?.files?.[0];
    if (!file || coverTarget === null) return;
    setError("");
    setBusy(true);
    try {
      await uploadNewsCover(coverTarget.id, file);
      setCoverTarget(null);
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
        <h2 className="flex-1 text-2xl font-bold">{t.admin.newsTitle}</h2>
        {canCreate ? (
          <Button onClick={() => setFormArticle(null)}>
            {t.admin.createNews}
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
        <EmptyState message={t.admin.noNews} />
      ) : (
        <div className="flex flex-col gap-3">
          {data.items.map((row) => (
            <Card key={row.id}>
              <CardContent className="flex flex-col gap-2 px-4 py-4">
                {row.cover_image_url ? (
                  <img
                    src={`${API_URL}${row.cover_image_url}`}
                    alt=""
                    className="h-32 w-full rounded-md object-cover"
                  />
                ) : null}
                <p className="font-semibold">
                  {language === "bn" && row.title_bn ? row.title_bn : row.title}
                </p>
                <p className="text-sm text-muted">
                  {row.status} · {t.admin.slug}: {row.slug}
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
                      onClick={() => setCoverTarget(row)}
                    >
                      {t.admin.uploadCover}
                    </Button>
                    <Button
                      variant="outline"
                      onClick={() => setFormArticle(row)}
                    >
                      {t.admin.editNews}
                    </Button>
                    {row.status !== "published" ? (
                      <Button
                        variant="outline"
                        onClick={() => setDeleteTarget(row)}
                      >
                        {t.admin.deleteNews}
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

      {formArticle !== undefined ? (
        <Modal
          title={
            formArticle === null ? t.admin.createNews : t.admin.editNews
          }
          onClose={() => setFormArticle(undefined)}
        >
          <NewsForm
            article={formArticle}
            onSave={handleSave}
            onCancel={() => setFormArticle(undefined)}
          />
        </Modal>
      ) : null}

      {deleteTarget !== null ? (
        <Modal title={t.admin.deleteNews} onClose={() => setDeleteTarget(null)}>
          <p className="text-sm">{t.admin.deleteNewsConfirm}</p>
          <p className="mt-2 text-sm font-medium">{deleteTarget.title}</p>
          <div className="mt-4 flex gap-2">
            <Button disabled={busy} onClick={() => void handleDelete()}>
              {t.admin.deleteNews}
            </Button>
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>
              {t.admin.cancel}
            </Button>
          </div>
        </Modal>
      ) : null}

      {coverTarget !== null ? (
        <Modal title={t.admin.uploadCover} onClose={() => setCoverTarget(null)}>
          <p className="text-sm font-medium">{coverTarget.title}</p>
          <input
            ref={fileRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className="mt-3 w-full text-sm"
          />
          <div className="mt-4 flex gap-2">
            <Button disabled={busy} onClick={() => void handleCoverUpload()}>
              {t.admin.uploadCover}
            </Button>
            <Button variant="outline" onClick={() => setCoverTarget(null)}>
              {t.admin.cancel}
            </Button>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}
