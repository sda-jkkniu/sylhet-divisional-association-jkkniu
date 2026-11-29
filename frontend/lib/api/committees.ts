/**Admin committee API calls (Phase 15 Step 3).

Wraps the Phase 12 committee endpoints: list (with type /
current filters), create, update, delete, position CRUD and
member assign / change / remove.
*/

import { apiFetch } from "./client";
import type { AdminStudent } from "./students";

export interface CommitteePosition {
  id: string;
  committee_id: string;
  title: string;
  title_bn: string | null;
  max_members: number | null;
  sort_order: number;
  members_count: number;
}

export interface CommitteeMember {
  id: string;
  committee_id: string;
  student_id: string;
  position: { id: string; title: string };
  student: AdminStudent;
  assigned_at: string;
}

export interface Committee {
  id: string;
  name: string;
  name_bn: string | null;
  committee_type: string;
  term_start: string;
  term_end: string;
  is_current: boolean;
  description: string | null;
  positions_count: number;
  members_count: number;
  positions?: CommitteePosition[];
  members?: CommitteeMember[];
}

export interface CommitteeListResponse {
  total: number;
  limit: number;
  offset: number;
  items: Committee[];
}

export interface CommitteeFormValues {
  name: string;
  name_bn: string;
  committee_type: string;
  term_start: string;
  term_end: string;
  is_current: boolean;
  description: string;
}

export function listCommittees(params: {
  q?: string;
  committee_type?: string;
  is_current?: boolean;
  limit?: number;
  offset?: number;
}): Promise<CommitteeListResponse> {
  const search = new URLSearchParams();
  if (params.q) search.set("q", params.q);
  if (params.committee_type) search.set("committee_type", params.committee_type);
  if (params.is_current !== undefined)
    search.set("is_current", String(params.is_current));
  search.set("limit", String(params.limit ?? 20));
  search.set("offset", String(params.offset ?? 0));
  return apiFetch<CommitteeListResponse>(
    `/api/v1/committees?${search.toString()}`,
  );
}

export function getCommittee(id: string): Promise<Committee> {
  return apiFetch<Committee>(`/api/v1/committees/${id}`);
}

export function createCommittee(
  values: CommitteeFormValues,
): Promise<Committee> {
  return apiFetch<Committee>("/api/v1/committees", {
    method: "POST",
    body: JSON.stringify({
      ...values,
      name_bn: values.name_bn || null,
      description: values.description || null,
    }),
  });
}

export function updateCommittee(
  id: string,
  values: Partial<CommitteeFormValues>,
): Promise<Committee> {
  return apiFetch<Committee>(`/api/v1/committees/${id}`, {
    method: "PATCH",
    body: JSON.stringify(values),
  });
}

export function deleteCommittee(id: string): Promise<{ deleted: boolean }> {
  return apiFetch<{ deleted: boolean }>(`/api/v1/committees/${id}`, {
    method: "DELETE",
  });
}

export interface PositionFormValues {
  title: string;
  title_bn: string;
  max_members: string;
  sort_order: string;
}

export function createPosition(
  committeeId: string,
  values: PositionFormValues,
): Promise<CommitteePosition> {
  return apiFetch<CommitteePosition>(
    `/api/v1/committees/${committeeId}/positions`,
    {
      method: "POST",
      body: JSON.stringify({
        title: values.title,
        title_bn: values.title_bn || null,
        max_members: values.max_members ? Number(values.max_members) : null,
        sort_order: Number(values.sort_order || 0),
      }),
    },
  );
}

export function updatePosition(
  committeeId: string,
  positionId: string,
  values: Partial<PositionFormValues>,
): Promise<CommitteePosition> {
  const body: Record<string, unknown> = {};
  if (values.title !== undefined) body.title = values.title;
  if (values.title_bn !== undefined) body.title_bn = values.title_bn || null;
  if (values.max_members !== undefined)
    body.max_members = values.max_members ? Number(values.max_members) : null;
  if (values.sort_order !== undefined)
    body.sort_order = Number(values.sort_order || 0);
  return apiFetch<CommitteePosition>(
    `/api/v1/committees/${committeeId}/positions/${positionId}`,
    { method: "PATCH", body: JSON.stringify(body) },
  );
}

export function deletePosition(
  committeeId: string,
  positionId: string,
): Promise<{ deleted: boolean }> {
  return apiFetch<{ deleted: boolean }>(
    `/api/v1/committees/${committeeId}/positions/${positionId}`,
    { method: "DELETE" },
  );
}

export function assignMember(
  committeeId: string,
  studentId: string,
  positionId: string,
): Promise<CommitteeMember> {
  return apiFetch<CommitteeMember>(
    `/api/v1/committees/${committeeId}/members`,
    {
      method: "POST",
      body: JSON.stringify({
        student_id: studentId,
        position_id: positionId,
      }),
    },
  );
}

export function changeMemberPosition(
  committeeId: string,
  memberId: string,
  positionId: string,
): Promise<CommitteeMember> {
  return apiFetch<CommitteeMember>(
    `/api/v1/committees/${committeeId}/members/${memberId}`,
    {
      method: "PATCH",
      body: JSON.stringify({ position_id: positionId }),
    },
  );
}

export function removeMember(
  committeeId: string,
  memberId: string,
): Promise<{ deleted: boolean }> {
  return apiFetch<{ deleted: boolean }>(
    `/api/v1/committees/${committeeId}/members/${memberId}`,
    { method: "DELETE" },
  );
}
