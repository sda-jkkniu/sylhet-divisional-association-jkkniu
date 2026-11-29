/**Admin news API calls (Phase 15 Step 4).

Wraps the Phase 14 news endpoints: list (with status /
search filters), create, update (including the publishing
lifecycle and slug), delete, and the cover-image upload.
*/

import { apiFetch, apiUploadFile } from "./client";

export interface AdminNews {
  id: string;
  title: string;
  title_bn: string | null;
  slug: string;
  status: string;
  published_at: string | null;
  cover_image_url: string | null;
  body?: string;
  body_bn?: string | null;
  created_by_id?: string | null;
}

export interface NewsListResponse {
  total: number;
  limit: number;
  offset: number;
  items: AdminNews[];
}

export interface NewsFormValues {
  title: string;
  title_bn: string;
  slug: string;
  body: string;
  body_bn: string;
}

export function listNews(params: {
  status?: string;
  q?: string;
  limit?: number;
  offset?: number;
}): Promise<NewsListResponse> {
  const search = new URLSearchParams();
  if (params.status) search.set("status", params.status);
  if (params.q) search.set("q", params.q);
  search.set("limit", String(params.limit ?? 20));
  search.set("offset", String(params.offset ?? 0));
  return apiFetch<NewsListResponse>(`/api/v1/news?${search.toString()}`);
}

export function getNews(ref: string): Promise<AdminNews> {
  return apiFetch<AdminNews>(`/api/v1/news/${ref}`);
}

export function createNews(values: NewsFormValues): Promise<AdminNews> {
  return apiFetch<AdminNews>("/api/v1/news", {
    method: "POST",
    body: JSON.stringify({
      title: values.title,
      title_bn: values.title_bn || null,
      slug: values.slug || null,
      body: values.body,
      body_bn: values.body_bn || null,
    }),
  });
}

export function updateNews(
  ref: string,
  values: Partial<NewsFormValues> & { status?: string },
): Promise<AdminNews> {
  return apiFetch<AdminNews>(`/api/v1/news/${ref}`, {
    method: "PATCH",
    body: JSON.stringify(values),
  });
}

export function deleteNews(ref: string): Promise<{ deleted: boolean }> {
  return apiFetch<{ deleted: boolean }>(`/api/v1/news/${ref}`, {
    method: "DELETE",
  });
}

export function uploadNewsCover(ref: string, file: File): Promise<AdminNews> {
  const form = new FormData();
  form.append("file", file);
  return apiUploadFile<AdminNews>(`/api/v1/news/${ref}/cover`, form);
}
