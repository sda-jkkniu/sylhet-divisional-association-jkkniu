/**Admin notice API calls (Phase 15 Step 4).

Wraps the Phase 14 notice endpoints: list (with status /
category filters), create, update (including the publishing
lifecycle and pin), delete, and the PDF attachment upload.
*/

import { apiFetch, apiUploadFile } from "./client";

export interface AdminNotice {
  id: string;
  title: string;
  title_bn: string | null;
  status: string;
  is_pinned: boolean;
  category: string | null;
  published_at: string | null;
  pdf_url: string | null;
  body?: string;
  body_bn?: string | null;
  created_by_id?: string | null;
}

export interface NoticeListResponse {
  total: number;
  limit: number;
  offset: number;
  items: AdminNotice[];
}

export interface NoticeFormValues {
  title: string;
  title_bn: string;
  body: string;
  body_bn: string;
  category: string;
  is_pinned: boolean;
}

export function listNotices(params: {
  status?: string;
  category?: string;
  q?: string;
  limit?: number;
  offset?: number;
}): Promise<NoticeListResponse> {
  const search = new URLSearchParams();
  if (params.status) search.set("status", params.status);
  if (params.category) search.set("category", params.category);
  if (params.q) search.set("q", params.q);
  search.set("limit", String(params.limit ?? 20));
  search.set("offset", String(params.offset ?? 0));
  return apiFetch<NoticeListResponse>(`/api/v1/notices?${search.toString()}`);
}

export function getNotice(id: string): Promise<AdminNotice> {
  return apiFetch<AdminNotice>(`/api/v1/notices/${id}`);
}

export function createNotice(values: NoticeFormValues): Promise<AdminNotice> {
  return apiFetch<AdminNotice>("/api/v1/notices", {
    method: "POST",
    body: JSON.stringify({
      title: values.title,
      title_bn: values.title_bn || null,
      body: values.body,
      body_bn: values.body_bn || null,
      category: values.category || null,
      is_pinned: values.is_pinned,
    }),
  });
}

export function updateNotice(
  id: string,
  values: Partial<NoticeFormValues> & { status?: string },
): Promise<AdminNotice> {
  return apiFetch<AdminNotice>(`/api/v1/notices/${id}`, {
    method: "PATCH",
    body: JSON.stringify(values),
  });
}

export function deleteNotice(id: string): Promise<{ deleted: boolean }> {
  return apiFetch<{ deleted: boolean }>(`/api/v1/notices/${id}`, {
    method: "DELETE",
  });
}

export function uploadNoticePdf(
  id: string,
  file: File,
): Promise<AdminNotice> {
  const form = new FormData();
  form.append("file", file);
  return apiUploadFile<AdminNotice>(`/api/v1/notices/${id}/attachment`, form);
}
