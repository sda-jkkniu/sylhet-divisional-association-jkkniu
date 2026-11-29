/**Admin membership API calls (Phase 15 Step 2).

Wraps the Phase 11 membership endpoints: list (with status
filter and search), detail (documents + history), approve
(returns the one-time temporary password), reject,
under-review, renew, suspend, reactivate, expire-overdue,
and private document download. The public apply + status
lookup live at the bottom (Phase 16 Step 1).
*/

import { apiDownload, apiFetch, apiUploadFile, saveBlob } from "./client";
import type { AdminStudent } from "./students";

export interface MembershipDocument {
  id: string;
  document_type: string;
  file_name: string;
  file_size: number;
}

export interface MembershipHistoryRow {
  old_status: string | null;
  new_status: string;
  note: string | null;
  created_at: string;
}

export interface Membership {
  id: string;
  application_id: string;
  membership_number: string | null;
  status: string;
  applied_at: string;
  reviewed_at: string | null;
  rejection_reason: string | null;
  valid_from: string | null;
  valid_until: string | null;
  student: AdminStudent;
  documents?: MembershipDocument[];
  history?: MembershipHistoryRow[];
  temporary_password?: string | null;
  user_email?: string;
}

export interface MembershipListResponse {
  total: number;
  limit: number;
  offset: number;
  items: Membership[];
}

export function listMemberships(params: {
  q?: string;
  status?: string;
  limit?: number;
  offset?: number;
}): Promise<MembershipListResponse> {
  const search = new URLSearchParams();
  if (params.q) search.set("q", params.q);
  if (params.status) search.set("status", params.status);
  search.set("limit", String(params.limit ?? 20));
  search.set("offset", String(params.offset ?? 0));
  return apiFetch<MembershipListResponse>(
    `/api/v1/memberships?${search.toString()}`,
  );
}

export function getMembership(id: string): Promise<Membership> {
  return apiFetch<Membership>(`/api/v1/memberships/${id}`);
}

export function approveMembership(id: string): Promise<Membership> {
  return apiFetch<Membership>(`/api/v1/memberships/${id}/approve`, {
    method: "POST",
  });
}

export function rejectMembership(
  id: string,
  reason: string,
): Promise<Membership> {
  return apiFetch<Membership>(`/api/v1/memberships/${id}/reject`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export function markUnderReview(id: string): Promise<Membership> {
  return apiFetch<Membership>(`/api/v1/memberships/${id}/under-review`, {
    method: "POST",
  });
}

export function renewMembership(
  id: string,
  note?: string,
): Promise<Membership> {
  return apiFetch<Membership>(`/api/v1/memberships/${id}/renew`, {
    method: "POST",
    body: JSON.stringify({ note: note || null }),
  });
}

export function suspendMembership(
  id: string,
  reason: string,
): Promise<Membership> {
  return apiFetch<Membership>(`/api/v1/memberships/${id}/suspend`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export function reactivateMembership(
  id: string,
  reason: string,
): Promise<Membership> {
  return apiFetch<Membership>(`/api/v1/memberships/${id}/reactivate`, {
    method: "POST",
    body: JSON.stringify({ reason }),
  });
}

export function expireOverdueMemberships(): Promise<{
  expired: number;
  membership_ids: string[];
}> {
  return apiFetch(`/api/v1/memberships/expire-overdue`, { method: "POST" });
}

export async function downloadDocument(
  membershipId: string,
  document: MembershipDocument,
): Promise<void> {
  const blob = await apiDownload(
    `/api/v1/memberships/${membershipId}/documents/${document.id}`,
  );
  saveBlob(blob, document.file_name);
}

/**Public application-status lookup (Phase 16 Step 1).

No login, no student details in the response — only the
status and the review outcome for one application number.
*/
export interface ApplicationStatus {
  application_id: string;
  membership_number: string | null;
  status: string;
  applied_at: string;
  reviewed_at: string | null;
  rejection_reason: string | null;
  valid_from: string | null;
  valid_until: string | null;
}

export interface ApplyResponse {
  id: string;
  application_id: string;
  membership_number: string | null;
  status: string;
  applied_at: string;
}

export function applyForMembership(form: FormData): Promise<ApplyResponse> {
  return apiUploadFile<ApplyResponse>("/api/v1/memberships/apply", form);
}

export function getApplicationStatus(
  applicationId: string,
): Promise<ApplicationStatus> {
  const search = new URLSearchParams({ application_id: applicationId });
  return apiFetch<ApplicationStatus>(
    `/api/v1/memberships/status?${search.toString()}`,
  );
}
