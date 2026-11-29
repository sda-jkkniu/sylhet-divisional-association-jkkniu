/**Admin album detail page (Phase 15 Step 4).

Media grid with photo/video preview, direct upload from
the phone or PC (JPG/PNG/WebP photo, MP4 video), bilingual
captions, cover selection (one cover per album), sort
order editing and delete.
*/

"use client";

import { useRef, useState, type FormEvent } from "react";
import { useParams } from "next/navigation";
import { useAuth } from "@/lib/auth/auth-context";
import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import { API_URL, ApiError } from "@/lib/api/client";
import {
  deleteMedia,
  getAlbum,
  updateMedia,
  uploadMedia,
  type GalleryMedia,
} from "@/lib/api/gallery";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";
import { Modal } from "@/components/admin/Modal";

export default function AdminAlbumDetailPage() {
  const params = useParams();
  const id = typeof params.id === "string" ? params.id : "";
  const { t, language } = useLanguage();
  const { user } = useAuth();
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [captionEn, setCaptionEn] = useState("");
  const [captionBn, setCaptionBn] = useState("");
  const [asCover, setAsCover] = useState(false);
  const [editingMedia, setEditingMedia] = useState<GalleryMedia | null>(null);
  const [editCaptionEn, setEditCaptionEn] = useState("");
  const [editCaptionBn, setEditCaptionBn] = useState("");
  const [editSortOrder, setEditSortOrder] = useState("0");
  const [deleteTarget, setDeleteTarget] = useState<GalleryMedia | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const { data, failed, retry } = useApi(
    () => getAlbum(id),
    `${id}:${refresh}`,
  );

  const canManage = user?.permissions.includes("gallery.manage") ?? false;

  async function handleUpload(event: FormEvent) {
    event.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!file) return;
    setError("");
    setBusy(true);
    try {
      await uploadMedia(id, file, {
        caption_en: captionEn,
        caption_bn: captionBn,
        is_cover: asCover,
      });
      setCaptionEn("");
      setCaptionBn("");
      setAsCover(false);
      if (fileRef.current) fileRef.current.value = "";
      setRefresh((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  async function handleEditSave() {
    if (editingMedia === null) return;
    setError("");
    setBusy(true);
    try {
      await updateMedia(id, editingMedia.id, {
        caption_en: editCaptionEn,
        caption_bn: editCaptionBn,
        sort_order: Number(editSortOrder || 0),
      });
      setEditingMedia(null);
      setRefresh((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  async function handleSetCover(media: GalleryMedia) {
    setError("");
    setBusy(true);
    try {
      await updateMedia(id, media.id, { is_cover: true });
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
      await deleteMedia(id, deleteTarget.id);
      setDeleteTarget(null);
      setRefresh((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  if (id === "") return <EmptyState message={t.common.empty} />;
  if (failed) return <ErrorState onRetry={retry} />;
  if (data === null) return <LoadingState />;

  const media = data.media ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-2xl font-bold">
        {language === "bn" && data.title_bn ? data.title_bn : data.title}
      </h2>
      <p className="text-sm text-muted">
        {data.status} · {media.length} {t.admin.mediaItems}
      </p>
      {error ? (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
          {error}
        </p>
      ) : null}

      {canManage ? (
        <Card>
          <CardHeader>
            <CardTitle>{t.admin.uploadMedia}</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleUpload} className="flex flex-col gap-3">
              <input
                ref={fileRef}
                type="file"
                accept="image/jpeg,image/png,image/webp,video/mp4"
                className="w-full text-sm"
              />
              <input
                value={captionEn}
                onChange={(e) => setCaptionEn(e.target.value)}
                placeholder={t.admin.captionEn}
                className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
              />
              <input
                value={captionBn}
                onChange={(e) => setCaptionBn(e.target.value)}
                placeholder={t.admin.captionBn}
                className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
              />
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={asCover}
                  onChange={(e) => setAsCover(e.target.checked)}
                  className="h-5 w-5"
                />
                {t.admin.setCover}
              </label>
              <div>
                <Button type="submit" disabled={busy}>
                  {t.admin.uploadMedia}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      {media.length === 0 ? (
        <EmptyState message={t.admin.noMedia} />
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {media.map((row) => (
            <Card key={row.id}>
              <CardContent className="flex flex-col gap-2 px-4 py-4">
                {row.media_type === "video" ? (
                  <video
                    src={`${API_URL}${row.file_url}`}
                    controls
                    className="h-40 w-full rounded-md bg-black object-cover"
                  />
                ) : (
                  <img
                    src={`${API_URL}${row.file_url}`}
                    alt={row.caption_en ?? ""}
                    className="h-40 w-full rounded-md object-cover"
                  />
                )}
                <p className="text-sm font-medium">
                  {row.caption_en ?? row.caption_bn ?? ""}
                  {row.is_cover ? ` · ${t.admin.cover}` : ""}
                </p>
                <p className="text-xs text-muted">
                  {t.admin.sortOrder}: {row.sort_order}
                </p>
                {canManage ? (
                  <div className="flex flex-wrap gap-2">
                    {!row.is_cover ? (
                      <Button
                        variant="outline"
                        disabled={busy}
                        onClick={() => void handleSetCover(row)}
                      >
                        {t.admin.setCover}
                      </Button>
                    ) : null}
                    <Button
                      variant="outline"
                      onClick={() => {
                        setEditingMedia(row);
                        setEditCaptionEn(row.caption_en ?? "");
                        setEditCaptionBn(row.caption_bn ?? "");
                        setEditSortOrder(String(row.sort_order));
                      }}
                    >
                      {t.admin.editMedia}
                    </Button>
                    <Button
                      variant="outline"
                      onClick={() => setDeleteTarget(row)}
                    >
                      {t.admin.deleteMedia}
                    </Button>
                  </div>
                ) : null}
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {editingMedia !== null ? (
        <Modal
          title={t.admin.editMedia}
          onClose={() => setEditingMedia(null)}
        >
          <div className="flex flex-col gap-3">
            <input
              value={editCaptionEn}
              onChange={(e) => setEditCaptionEn(e.target.value)}
              placeholder={t.admin.captionEn}
              className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
            />
            <input
              value={editCaptionBn}
              onChange={(e) => setEditCaptionBn(e.target.value)}
              placeholder={t.admin.captionBn}
              className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
            />
            <input
              type="number"
              value={editSortOrder}
              onChange={(e) => setEditSortOrder(e.target.value)}
              placeholder={t.admin.sortOrder}
              className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
            />
            <div className="flex gap-2">
              <Button disabled={busy} onClick={() => void handleEditSave()}>
                {t.admin.save}
              </Button>
              <Button variant="outline" onClick={() => setEditingMedia(null)}>
                {t.admin.cancel}
              </Button>
            </div>
          </div>
        </Modal>
      ) : null}

      {deleteTarget !== null ? (
        <Modal title={t.admin.deleteMedia} onClose={() => setDeleteTarget(null)}>
          <p className="text-sm">{t.admin.deleteMediaConfirm}</p>
          <div className="mt-4 flex gap-2">
            <Button disabled={busy} onClick={() => void handleDelete()}>
              {t.admin.deleteMedia}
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
