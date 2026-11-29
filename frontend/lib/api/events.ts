/**Admin event API calls (Phase 15 Step 3).

Wraps the Phase 13 event endpoints: list (with status /
search filters), create, update (including the status
lifecycle), delete, participant list, admin registration,
attendance marking and CSV export.
*/

import { apiDownload, apiFetch, saveBlob } from "./client";
import type { AdminStudent } from "./students";

export interface AdminEvent {
  id: string;
  slug: string;
  title: string;
  title_bn: string | null;
  event_date: string;
  end_time: string | null;
  location: string | null;
  status: string;
  max_participants: number | null;
  registration_open: boolean;
  registrations_count: number;
  description?: string | null;
  description_bn?: string | null;
  cover_image_url?: string | null;
  created_by_id?: string | null;
}

export interface EventListResponse {
  total: number;
  limit: number;
  offset: number;
  items: AdminEvent[];
}

export interface EventFormValues {
  title: string;
  title_bn: string;
  slug: string;
  description: string;
  description_bn: string;
  event_date: string;
  end_time: string;
  location: string;
  max_participants: string;
  registration_open: boolean;
}

export function listEvents(params: {
  q?: string;
  status?: string;
  upcoming?: boolean;
  limit?: number;
  offset?: number;
}): Promise<EventListResponse> {
  const search = new URLSearchParams();
  if (params.q) search.set("q", params.q);
  if (params.status) search.set("status", params.status);
  if (params.upcoming) search.set("upcoming", "true");
  search.set("limit", String(params.limit ?? 20));
  search.set("offset", String(params.offset ?? 0));
  return apiFetch<EventListResponse>(`/api/v1/events?${search.toString()}`);
}

export function getEvent(ref: string): Promise<AdminEvent> {
  return apiFetch<AdminEvent>(`/api/v1/events/${ref}`);
}

export function createEvent(values: EventFormValues): Promise<AdminEvent> {
  return apiFetch<AdminEvent>("/api/v1/events", {
    method: "POST",
    body: JSON.stringify({
      title: values.title,
      title_bn: values.title_bn || null,
      slug: values.slug || null,
      description: values.description || null,
      description_bn: values.description_bn || null,
      event_date: values.event_date,
      end_time: values.end_time || null,
      location: values.location || null,
      max_participants: values.max_participants
        ? Number(values.max_participants)
        : null,
      registration_open: values.registration_open,
    }),
  });
}

export function updateEvent(
  ref: string,
  values: Partial<EventFormValues> & { status?: string },
): Promise<AdminEvent> {
  const body: Record<string, unknown> = { ...values };
  if (typeof body.max_participants === "string") {
    body.max_participants = body.max_participants
      ? Number(body.max_participants)
      : null;
  }
  return apiFetch<AdminEvent>(`/api/v1/events/${ref}`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export function deleteEvent(ref: string): Promise<{ deleted: boolean }> {
  return apiFetch<{ deleted: boolean }>(`/api/v1/events/${ref}`, {
    method: "DELETE",
  });
}

export interface EventRegistration {
  id: string;
  event_id: string;
  student_id: string;
  student: AdminStudent;
  status: string;
  registered_at: string;
}

export function listRegistrations(
  eventRef: string,
  status?: string,
): Promise<{ items: EventRegistration[]; total: number }> {
  const search = new URLSearchParams();
  if (status) search.set("status", status);
  const query = search.toString();
  return apiFetch<{ items: EventRegistration[]; total: number }>(
    `/api/v1/events/${eventRef}/registrations${query ? `?${query}` : ""}`,
  );
}

export function adminRegister(
  eventRef: string,
  studentId: string,
): Promise<EventRegistration> {
  return apiFetch<EventRegistration>(
    `/api/v1/events/${eventRef}/registrations`,
    {
      method: "POST",
      body: JSON.stringify({ student_id: studentId }),
    },
  );
}

export function markAttended(
  eventRef: string,
  registrationId: string,
): Promise<EventRegistration> {
  return apiFetch<EventRegistration>(
    `/api/v1/events/${eventRef}/registrations/${registrationId}`,
    {
      method: "PATCH",
      body: JSON.stringify({ status: "attended" }),
    },
  );
}

export async function exportRegistrations(
  eventRef: string,
  slug: string,
): Promise<void> {
  const blob = await apiDownload(
    `/api/v1/events/${eventRef}/registrations/export`,
  );
  const stamp = new Date().toISOString().slice(0, 10).replaceAll("-", "");
  saveBlob(blob, `event-${slug}-registrations-${stamp}.csv`);
}
