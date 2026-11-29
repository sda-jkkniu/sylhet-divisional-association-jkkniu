/**Member self-service API calls (Phase 15 Step 2).

The logged-in Member's own profile (GET/PATCH /members/me)
and their own event registrations
(GET /members/me/registrations). Cancelling a registration
uses the self-service endpoint from Phase 13 Step 2.
*/

import { apiFetch } from "./client";
import type { AdminStudent } from "./students";

export interface MyRegistration {
  id: string;
  status: string;
  registered_at: string | null;
  event: {
    id: string;
    title: string;
    title_bn: string | null;
    event_date: string;
    end_time: string | null;
    status: string;
    location: string | null;
  };
}

export function getMyProfile(): Promise<AdminStudent> {
  return apiFetch<AdminStudent>("/api/v1/members/me");
}

export function updateMyProfile(values: {
  phone?: string | null;
  email?: string | null;
  current_address?: string | null;
  public_directory_consent?: boolean;
  profile_photo_consent?: boolean;
}): Promise<AdminStudent> {
  return apiFetch<AdminStudent>("/api/v1/members/me", {
    method: "PATCH",
    body: JSON.stringify(values),
  });
}

export function getMyRegistrations(): Promise<{ items: MyRegistration[] }> {
  return apiFetch<{ items: MyRegistration[] }>(
    "/api/v1/members/me/registrations",
  );
}

export function registerForEvent(
  eventId: string,
): Promise<{ id: string; status: string }> {
  return apiFetch<{ id: string; status: string }>(
    `/api/v1/events/${eventId}/register`,
    { method: "POST" },
  );
}

export function cancelMyRegistration(
  eventId: string,
): Promise<{ detail: string }> {
  return apiFetch<{ detail: string }>(
    `/api/v1/events/${eventId}/register`,
    { method: "DELETE" },
  );
}
