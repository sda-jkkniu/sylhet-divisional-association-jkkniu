/**Admin student API calls (Phase 15 Step 2).

Wraps the Phase 10 student endpoints: list (with filters),
create, update, deactivate (soft-delete), CSV export and the
bulk CSV/Excel import (template, preview, import).
*/

import {
  apiDownload,
  apiFetch,
  apiUploadFile,
  saveBlob,
} from "./client";

export interface AdminStudent {
  id: string;
  full_name: string;
  full_name_bn: string | null;
  department: { code: string; name: string };
  session: string;
  status: string;
  committee_position: string | null;
  photo_url: string | null;
  is_active: boolean;
  university_student_id?: string;
  phone?: string;
  email?: string;
  district?: { name: string };
  upazila?: string;
  current_address?: string;
  permanent_address?: string;
  public_directory_consent?: boolean;
  profile_photo_consent?: boolean;
}

export interface StudentListParams {
  q?: string;
  department?: string;
  session?: string;
  district?: string;
  status?: string;
  include_inactive?: boolean;
  limit?: number;
  offset?: number;
}

export interface StudentListResponse {
  total: number;
  limit: number;
  offset: number;
  items: AdminStudent[];
}

export interface StudentFormValues {
  full_name: string;
  full_name_bn: string;
  department_id: string;
  session: string;
  district_id: string;
  upazila: string;
  university_student_id: string;
  phone: string;
  email: string;
  current_address: string;
  permanent_address: string;
  status: string;
  public_directory_consent: boolean;
  profile_photo_consent: boolean;
}

export function listStudents(
  params: StudentListParams,
): Promise<StudentListResponse> {
  const search = new URLSearchParams();
  if (params.q) search.set("q", params.q);
  if (params.department) search.set("department", params.department);
  if (params.session) search.set("session", params.session);
  if (params.district) search.set("district", params.district);
  if (params.status) search.set("status", params.status);
  if (params.include_inactive) search.set("include_inactive", "true");
  search.set("limit", String(params.limit ?? 20));
  search.set("offset", String(params.offset ?? 0));
  return apiFetch<StudentListResponse>(
    `/api/v1/students?${search.toString()}`,
  );
}

export function getStudent(id: string): Promise<AdminStudent> {
  return apiFetch<AdminStudent>(`/api/v1/students/${id}`);
}

export function createStudent(
  values: StudentFormValues,
): Promise<AdminStudent> {
  return apiFetch<AdminStudent>("/api/v1/students", {
    method: "POST",
    body: JSON.stringify({
      ...values,
      full_name_bn: values.full_name_bn || null,
      upazila: values.upazila || null,
      phone: values.phone || null,
      email: values.email || null,
      current_address: values.current_address || null,
      permanent_address: values.permanent_address || null,
    }),
  });
}

export function updateStudent(
  id: string,
  values: Partial<StudentFormValues>,
): Promise<AdminStudent> {
  return apiFetch<AdminStudent>(`/api/v1/students/${id}`, {
    method: "PATCH",
    body: JSON.stringify(values),
  });
}

export function deactivateStudent(id: string): Promise<AdminStudent> {
  return apiFetch<AdminStudent>(`/api/v1/students/${id}`, {
    method: "DELETE",
  });
}

export async function exportStudents(
  params: StudentListParams,
): Promise<void> {
  const search = new URLSearchParams();
  if (params.q) search.set("q", params.q);
  if (params.department) search.set("department", params.department);
  if (params.session) search.set("session", params.session);
  if (params.district) search.set("district", params.district);
  if (params.status) search.set("status", params.status);
  if (params.include_inactive) search.set("include_inactive", "true");
  const blob = await apiDownload(
    `/api/v1/students/export?${search.toString()}`,
  );
  const stamp = new Date().toISOString().slice(0, 10).replaceAll("-", "");
  saveBlob(blob, `students-export-${stamp}.csv`);
}

export async function downloadImportTemplate(
  format: "csv" | "xlsx",
): Promise<void> {
  const blob = await apiDownload(
    `/api/v1/students/import/template?format=${format}`,
  );
  saveBlob(
    blob,
    format === "csv"
      ? "students-import-template.csv"
      : "students-import-template.xlsx",
  );
}

export interface ImportRow {
  row_number: number;
  valid: boolean;
  errors: string[];
  data: Record<string, string>;
}

export interface ImportPreview {
  filename: string;
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  rows: ImportRow[];
}

export interface ImportResult {
  filename: string;
  total_rows: number;
  inserted: number;
  skipped: number;
  inserted_ids: string[];
  errors: { row_number: number; errors: string[] }[];
}

export function previewImport(file: File): Promise<ImportPreview> {
  const form = new FormData();
  form.append("file", file);
  return apiUploadFile<ImportPreview>("/api/v1/students/import/preview", form);
}

export function importStudents(file: File): Promise<ImportResult> {
  const form = new FormData();
  form.append("file", file);
  return apiUploadFile<ImportResult>("/api/v1/students/import", form);
}
