/**Admin gallery API calls (Phase 15 Step 4).

Wraps the Phase 14 gallery endpoints: album list / create /
update (including the draft <-> published toggle) / delete,
and media upload (photo or video, with bilingual captions,
cover flag and sort order) / update / delete.
*/

import { apiFetch, apiUploadFile } from "./client";

export interface GalleryMedia {
  id: string;
  album_id: string;
  media_type: string;
  file_url: string;
  caption_en: string | null;
  caption_bn: string | null;
  is_cover: boolean;
  sort_order: number;
}

export interface GalleryAlbum {
  id: string;
  title: string;
  title_bn: string | null;
  description: string | null;
  status: string;
  event_id: string | null;
  media_count: number;
  cover_url: string | null;
  media?: GalleryMedia[];
}

export interface AlbumListResponse {
  total: number;
  limit: number;
  offset: number;
  items: GalleryAlbum[];
}

export interface AlbumFormValues {
  title: string;
  title_bn: string;
  description: string;
  event_id: string;
}

export function listAlbums(params: {
  status?: string;
  event_id?: string;
  q?: string;
  limit?: number;
  offset?: number;
}): Promise<AlbumListResponse> {
  const search = new URLSearchParams();
  if (params.status) search.set("status", params.status);
  if (params.event_id) search.set("event_id", params.event_id);
  if (params.q) search.set("q", params.q);
  search.set("limit", String(params.limit ?? 20));
  search.set("offset", String(params.offset ?? 0));
  return apiFetch<AlbumListResponse>(
    `/api/v1/gallery/albums?${search.toString()}`,
  );
}

export function getAlbum(id: string): Promise<GalleryAlbum> {
  return apiFetch<GalleryAlbum>(`/api/v1/gallery/albums/${id}`);
}

export function createAlbum(values: AlbumFormValues): Promise<GalleryAlbum> {
  return apiFetch<GalleryAlbum>("/api/v1/gallery/albums", {
    method: "POST",
    body: JSON.stringify({
      title: values.title,
      title_bn: values.title_bn || null,
      description: values.description || null,
      event_id: values.event_id || null,
    }),
  });
}

export function updateAlbum(
  id: string,
  values: Partial<AlbumFormValues> & { status?: string },
): Promise<GalleryAlbum> {
  return apiFetch<GalleryAlbum>(`/api/v1/gallery/albums/${id}`, {
    method: "PATCH",
    body: JSON.stringify(values),
  });
}

export function deleteAlbum(id: string): Promise<{ deleted: boolean }> {
  return apiFetch<{ deleted: boolean }>(`/api/v1/gallery/albums/${id}`, {
    method: "DELETE",
  });
}

export function uploadMedia(
  albumId: string,
  file: File,
  fields: {
    caption_en?: string;
    caption_bn?: string;
    sort_order?: string;
    is_cover?: boolean;
  },
): Promise<GalleryMedia> {
  const form = new FormData();
  form.append("file", file);
  if (fields.caption_en) form.append("caption_en", fields.caption_en);
  if (fields.caption_bn) form.append("caption_bn", fields.caption_bn);
  if (fields.sort_order) form.append("sort_order", fields.sort_order);
  form.append("is_cover", String(fields.is_cover ?? false));
  return apiUploadFile<GalleryMedia>(
    `/api/v1/gallery/albums/${albumId}/media`,
    form,
  );
}

export function updateMedia(
  albumId: string,
  mediaId: string,
  values: {
    caption_en?: string;
    caption_bn?: string;
    sort_order?: number;
    is_cover?: boolean;
  },
): Promise<GalleryMedia> {
  return apiFetch<GalleryMedia>(
    `/api/v1/gallery/albums/${albumId}/media/${mediaId}`,
    { method: "PATCH", body: JSON.stringify(values) },
  );
}

export function deleteMedia(
  albumId: string,
  mediaId: string,
): Promise<{ deleted: boolean }> {
  return apiFetch<{ deleted: boolean }>(
    `/api/v1/gallery/albums/${albumId}/media/${mediaId}`,
    { method: "DELETE" },
  );
}
