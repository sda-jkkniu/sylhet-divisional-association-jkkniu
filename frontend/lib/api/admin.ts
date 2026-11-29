/**Admin dashboard API calls (Phase 15 Step 1).

Overview stats from ``GET /api/v1/admin/overview``, plus the
governance endpoints from Step 4: user list + role changes,
the audit-log viewer, and the contact-message inbox.
*/

import { apiFetch } from "./client";

export interface OverviewActivity {
  id: string;
  action: string;
  resource_type: string;
  user: string | null;
  created_at: string | null;
}

export interface AdminOverview {
  students: { total: number; current: number; alumni: number };
  memberships: { pending: number; active: number };
  events: { upcoming: number };
  content: {
    notices_published: number;
    news_published: number;
    albums_published: number;
  };
  recent_activity: OverviewActivity[];
}

export function fetchOverview(): Promise<AdminOverview> {
  return apiFetch<AdminOverview>("/api/v1/admin/overview");
}

export interface AdminUser {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  roles: string[];
  student_id: string | null;
  last_login_at: string | null;
  must_change_password: boolean;
  created_at: string | null;
}

export interface UserListResponse {
  total: number;
  limit: number;
  offset: number;
  items: AdminUser[];
}

export function listUsers(params: {
  q?: string;
  role?: string;
  limit?: number;
  offset?: number;
}): Promise<UserListResponse> {
  const search = new URLSearchParams();
  if (params.q) search.set("q", params.q);
  if (params.role) search.set("role", params.role);
  search.set("limit", String(params.limit ?? 20));
  search.set("offset", String(params.offset ?? 0));
  return apiFetch<UserListResponse>(`/api/v1/admin/users?${search.toString()}`);
}

export function updateUserRoles(
  userId: string,
  roles: string[],
): Promise<AdminUser> {
  return apiFetch<AdminUser>(`/api/v1/admin/users/${userId}/roles`, {
    method: "PATCH",
    body: JSON.stringify({ roles }),
  });
}

export interface AuditLogEntry {
  id: string;
  action: string;
  resource_type: string | null;
  resource_id: string | null;
  user: string | null;
  user_id: string | null;
  details: Record<string, unknown> | null;
  created_at: string | null;
}

export interface AuditLogListResponse {
  total: number;
  limit: number;
  offset: number;
  items: AuditLogEntry[];
}

export function listAuditLogs(params: {
  action?: string;
  resource_type?: string;
  user_id?: string;
  created_from?: string;
  created_to?: string;
  limit?: number;
  offset?: number;
}): Promise<AuditLogListResponse> {
  const search = new URLSearchParams();
  if (params.action) search.set("action", params.action);
  if (params.resource_type) search.set("resource_type", params.resource_type);
  if (params.user_id) search.set("user_id", params.user_id);
  if (params.created_from) search.set("created_from", params.created_from);
  if (params.created_to) search.set("created_to", params.created_to);
  search.set("limit", String(params.limit ?? 20));
  search.set("offset", String(params.offset ?? 0));
  return apiFetch<AuditLogListResponse>(
    `/api/v1/admin/audit-logs?${search.toString()}`,
  );
}

export interface ContactMessage {
  id: string;
  name: string;
  email: string;
  subject: string | null;
  message: string;
  status: string;
  created_at: string | null;
}

export interface ContactMessageListResponse {
  total: number;
  limit: number;
  offset: number;
  items: ContactMessage[];
}

export function listContactMessages(params: {
  status?: string;
  q?: string;
  limit?: number;
  offset?: number;
}): Promise<ContactMessageListResponse> {
  const search = new URLSearchParams();
  if (params.status) search.set("status", params.status);
  if (params.q) search.set("q", params.q);
  search.set("limit", String(params.limit ?? 20));
  search.set("offset", String(params.offset ?? 0));
  return apiFetch<ContactMessageListResponse>(
    `/api/v1/admin/contact-messages?${search.toString()}`,
  );
}

export function updateContactMessage(
  messageId: string,
  status: string,
): Promise<ContactMessage> {
  return apiFetch<ContactMessage>(
    `/api/v1/admin/contact-messages/${messageId}`,
    { method: "PATCH", body: JSON.stringify({ status }) },
  );
}
