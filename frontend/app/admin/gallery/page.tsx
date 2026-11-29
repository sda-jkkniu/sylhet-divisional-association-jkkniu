/**Admin gallery page (Phase 15 Step 4).

Album list with status filter, create/edit in a modal,
publish / back-to-draft buttons, delete (guarded by the
API), and a link to each album's media page.
*/

"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth/auth-context";
import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import { API_URL, ApiError } from "@/lib/api/client";
import {
  createAlbum,
  deleteAlbum,
  listAlbums,
  updateAlbum,
  type AlbumFormValues,
  type GalleryAlbum,
} from "@/lib/api/gallery";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";
import { Modal } from "@/components/admin/Modal";
import { AlbumForm } from "@/components/admin/AlbumForm";

const PAGE_SIZE = 20;
const STATUSES = ["draft", "published"];

export default function AdminGalleryPage() {
  const { t, language } = useLanguage();
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [formAlbum, setFormAlbum] = useState<GalleryAlbum | null | undefined>(
    undefined,
  );
  const [deleteTarget, setDeleteTarget] = useState<GalleryAlbum | null>(null);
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
  const { data, failed, retry } = useApi(() => listAlbums(params), key);

  const canManage = user?.permissions.includes("gallery.manage") ?? false;
  const totalPages =
    data === null ? 0 : Math.max(1, Math.ceil(data.total / PAGE_SIZE));

  async function handleSave(values: AlbumFormValues) {
    if (formAlbum === undefined) return;
    if (formAlbum === null) {
      await createAlbum(values);
    } else {
      await updateAlbum(formAlbum.id, values);
    }
    setFormAlbum(undefined);
    setRefresh((n) => n + 1);
  }

  async function handleStatus(album: GalleryAlbum, next: string) {
    setError("");
    setBusy(true);
    try {
      await updateAlbum(album.id, { status: next });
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
      await deleteAlbum(deleteTarget.id);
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
        <h2 className="flex-1 text-2xl font-bold">{t.admin.galleryTitle}</h2>
        {canManage ? (
          <Button onClick={() => setFormAlbum(null)}>
            {t.admin.createAlbum}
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
        <EmptyState message={t.admin.noAlbums} />
      ) : (
        <div className="flex flex-col gap-3">
          {data.items.map((row) => (
            <Card key={row.id}>
              <CardContent className="flex flex-col gap-2 px-4 py-4">
                {row.cover_url ? (
                  <img
                    src={`${API_URL}${row.cover_url}`}
                    alt=""
                    className="h-32 w-full rounded-md object-cover"
                  />
                ) : null}
                <Link
                  href={`/admin/gallery/${row.id}`}
                  className="font-semibold text-navy underline"
                >
                  {language === "bn" && row.title_bn ? row.title_bn : row.title}
                </Link>
                <p className="text-sm text-muted">
                  {row.status} · {row.media_count} {t.admin.mediaItems}
                </p>
                {canManage ? (
                  <div className="flex flex-wrap gap-2">
                    {row.status === "draft" ? (
                      <Button
                        variant="outline"
                        disabled={busy}
                        onClick={() => void handleStatus(row, "published")}
                      >
                        {t.admin.publishAlbum}
                      </Button>
                    ) : (
                      <Button
                        variant="outline"
                        disabled={busy}
                        onClick={() => void handleStatus(row, "draft")}
                      >
                        {t.admin.unpublishAlbum}
                      </Button>
                    )}
                    <Button
                      variant="outline"
                      onClick={() => setFormAlbum(row)}
                    >
                      {t.admin.editAlbum}
                    </Button>
                    <Button
                      variant="outline"
                      onClick={() => setDeleteTarget(row)}
                    >
                      {t.admin.deleteAlbum}
                    </Button>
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

      {formAlbum !== undefined ? (
        <Modal
          title={
            formAlbum === null ? t.admin.createAlbum : t.admin.editAlbum
          }
          onClose={() => setFormAlbum(undefined)}
        >
          <AlbumForm
            album={formAlbum}
            onSave={handleSave}
            onCancel={() => setFormAlbum(undefined)}
          />
        </Modal>
      ) : null}

      {deleteTarget !== null ? (
        <Modal title={t.admin.deleteAlbum} onClose={() => setDeleteTarget(null)}>
          <p className="text-sm">{t.admin.deleteAlbumConfirm}</p>
          <p className="mt-2 text-sm font-medium">{deleteTarget.title}</p>
          <div className="mt-4 flex gap-2">
            <Button disabled={busy} onClick={() => void handleDelete()}>
              {t.admin.deleteAlbum}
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
