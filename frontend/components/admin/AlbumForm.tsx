/**Create / edit gallery album form (Phase 15 Step 4).

Title, bilingual title and description; the album is
created as a draft and published from the list page.
*/

"use client";

import { useState, type FormEvent } from "react";
import { useLanguage } from "@/lib/i18n/language-context";
import { ApiError } from "@/lib/api/client";
import type { AlbumFormValues, GalleryAlbum } from "@/lib/api/gallery";
import { Button } from "@/components/ui/button";

const EMPTY: AlbumFormValues = {
  title: "",
  title_bn: "",
  description: "",
  event_id: "",
};

function valuesFrom(album: GalleryAlbum | null): AlbumFormValues {
  if (album === null) return EMPTY;
  return {
    title: album.title,
    title_bn: album.title_bn ?? "",
    description: album.description ?? "",
    event_id: album.event_id ?? "",
  };
}

export function AlbumForm({
  album,
  onSave,
  onCancel,
}: {
  album: GalleryAlbum | null;
  onSave: (values: AlbumFormValues) => Promise<void>;
  onCancel: () => void;
}) {
  const { t } = useLanguage();
  const [values, setValues] = useState<AlbumFormValues>(() =>
    valuesFrom(album),
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function set<K extends keyof AlbumFormValues>(
    key: K,
    value: AlbumFormValues[K],
  ) {
    setValues((prev) => ({ ...prev, [key]: value }));
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await onSave(values);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  const inputCls =
    "h-11 w-full rounded-md border border-line bg-white px-3 text-base";
  const labelCls = "flex flex-col gap-1.5";
  const labelTextCls = "text-sm font-medium";

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-4">
      {error ? (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
          {error}
        </p>
      ) : null}
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.albumTitle} *</span>
        <input
          required
          value={values.title}
          onChange={(e) => set("title", e.target.value)}
          className={inputCls}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.albumTitleBn}</span>
        <input
          value={values.title_bn}
          onChange={(e) => set("title_bn", e.target.value)}
          className={inputCls}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.albumDescription}</span>
        <textarea
          value={values.description}
          onChange={(e) => set("description", e.target.value)}
          className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
          rows={2}
        />
      </label>
      <div className="flex gap-2">
        <Button type="submit" disabled={busy}>
          {busy ? t.admin.saving : t.admin.save}
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          {t.admin.cancel}
        </Button>
      </div>
    </form>
  );
}
