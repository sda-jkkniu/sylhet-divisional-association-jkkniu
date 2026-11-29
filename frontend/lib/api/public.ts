/**Typed fetchers for the public read-only API (Phase 9 Step 1).

Shapes mirror ``backend/app/api/v1/public.py``. Only the approved
public fields are ever returned by the backend — no phone, email,
student ID, district or address reaches this file.
 */

import { apiFetch } from "./client";

export interface NoticeItem {
  id: string;
  title: string;
  title_bn: string | null;
  published_at: string | null;
  body?: string;
  body_bn?: string | null;
  pdf_url?: string | null;
}

export interface NewsItem {
  id: string;
  title: string;
  title_bn: string | null;
  published_at: string | null;
  cover_image_url: string | null;
  body?: string;
  body_bn?: string | null;
}

export interface EventItem {
  id: string;
  title: string;
  title_bn: string | null;
  event_date: string;
  location: string | null;
  status: string;
  cover_image_url: string | null;
  description?: string | null;
  registration_open?: boolean;
  max_participants?: number | null;
  registrations_count?: number;
}

export interface CommitteeMember {
  full_name: string;
  full_name_bn: string | null;
  department: string;
  session: string;
  photo_url: string | null;
}

export interface CommitteePosition {
  id: string;
  title: string;
  title_bn: string | null;
  members: CommitteeMember[];
}

export interface Committee {
  id: string;
  name: string;
  name_bn: string | null;
  term_start: string;
  term_end: string;
  is_current: boolean;
  description: string | null;
  positions: CommitteePosition[];
}

export interface StudentItem {
  id: string;
  full_name: string;
  full_name_bn: string | null;
  department: string;
  session: string;
  status: string;
  committee_position: string | null;
  photo_url: string | null;
}

export interface GalleryMediaItem {
  id: string;
  media_type: string;
  file_url: string;
  caption: string | null;
  is_cover: boolean;
  sort_order: number;
}

export interface GalleryAlbum {
  id: string;
  title: string;
  title_bn: string | null;
  description: string | null;
  cover_file_url: string | null;
  media_count: number;
  media?: GalleryMediaItem[];
}

export interface ReferenceItem {
  id: string;
  name: string;
  name_bn: string | null;
  code?: string | null;
}

export interface HomeData {
  notices: NoticeItem[];
  events: EventItem[];
  current_committee: Committee | null;
  gallery_preview: {
    id: string;
    media_type: string;
    file_url: string;
    caption: string | null;
    album_title: string;
  }[];
  stats: {
    students: number;
    members: number;
    events: number;
    committees: number;
  };
}

export interface Paged<T> {
  total: number;
  limit: number;
  offset: number;
  items: T[];
}

export function getHome(): Promise<HomeData> {
  return apiFetch<HomeData>("/api/v1/public/home");
}

export function listNotices(
  limit = 20,
  offset = 0,
): Promise<Paged<NoticeItem>> {
  return apiFetch<Paged<NoticeItem>>(
    `/api/v1/public/notices?limit=${limit}&offset=${offset}`,
  );
}

export function getNotice(id: string): Promise<NoticeItem> {
  return apiFetch<NoticeItem>(`/api/v1/public/notices/${id}`);
}

export function listNews(limit = 20, offset = 0): Promise<Paged<NewsItem>> {
  return apiFetch<Paged<NewsItem>>(
    `/api/v1/public/news?limit=${limit}&offset=${offset}`,
  );
}

export function getNews(id: string): Promise<NewsItem> {
  return apiFetch<NewsItem>(`/api/v1/public/news/${id}`);
}

export function listEvents(
  limit = 20,
  offset = 0,
): Promise<Paged<EventItem>> {
  return apiFetch<Paged<EventItem>>(
    `/api/v1/public/events?limit=${limit}&offset=${offset}`,
  );
}

export function getEvent(id: string): Promise<EventItem> {
  return apiFetch<EventItem>(`/api/v1/public/events/${id}`);
}

export function listCommittees(
  limit = 20,
  offset = 0,
): Promise<Paged<Committee>> {
  return apiFetch<Paged<Committee>>(
    `/api/v1/public/committees?limit=${limit}&offset=${offset}`,
  );
}

export function getCommittee(id: string): Promise<Committee> {
  return apiFetch<Committee>(`/api/v1/public/committees/${id}`);
}

export function listStudents(params: {
  department?: string;
  session?: string;
  status?: string;
  limit?: number;
  offset?: number;
}): Promise<Paged<StudentItem>> {
  const query = new URLSearchParams();
  if (params.department) query.set("department", params.department);
  if (params.session) query.set("session", params.session);
  if (params.status) query.set("status", params.status);
  query.set("limit", String(params.limit ?? 20));
  query.set("offset", String(params.offset ?? 0));
  return apiFetch<Paged<StudentItem>>(
    `/api/v1/public/students?${query.toString()}`,
  );
}

export function listAlbums(
  limit = 20,
  offset = 0,
): Promise<Paged<GalleryAlbum>> {
  return apiFetch<Paged<GalleryAlbum>>(
    `/api/v1/public/gallery/albums?limit=${limit}&offset=${offset}`,
  );
}

export function getAlbum(id: string): Promise<GalleryAlbum> {
  return apiFetch<GalleryAlbum>(`/api/v1/public/gallery/albums/${id}`);
}

export function listDistricts(): Promise<{ items: ReferenceItem[] }> {
  return apiFetch<{ items: ReferenceItem[] }>(
    "/api/v1/public/reference/districts",
  );
}

export function listDepartments(): Promise<{ items: ReferenceItem[] }> {
  return apiFetch<{ items: ReferenceItem[] }>(
    "/api/v1/public/reference/departments",
  );
}
