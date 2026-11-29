/**Admin students page (Phase 15 Step 2).

Search + department / district / session / status filters,
role-shaped table (phone and email only appear for
privileged roles — the API decides the shape), create/edit
in a modal, soft-deactivate, and role-shaped CSV export.
*/

"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useAuth } from "@/lib/auth/auth-context";
import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import { listDepartments, listDistricts } from "@/lib/api/public";
import {
  createStudent,
  deactivateStudent,
  exportStudents,
  listStudents,
  updateStudent,
  type AdminStudent,
  type StudentFormValues,
} from "@/lib/api/students";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";
import { Modal } from "@/components/admin/Modal";
import { StudentForm } from "@/components/admin/StudentForm";

const PAGE_SIZE = 20;

export default function AdminStudentsPage() {
  const { t } = useLanguage();
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [department, setDepartment] = useState("");
  const [district, setDistrict] = useState("");
  const [session, setSession] = useState("");
  const [status, setStatus] = useState("");
  const [includeInactive, setIncludeInactive] = useState(false);
  const [page, setPage] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [formStudent, setFormStudent] = useState<AdminStudent | null | undefined>(
    undefined,
  );
  const [deactivateTarget, setDeactivateTarget] = useState<AdminStudent | null>(
    null,
  );
  const [busy, setBusy] = useState(false);

  const params = useMemo(
    () => ({
      q: q.trim() || undefined,
      department: department || undefined,
      district: district || undefined,
      session: session.trim() || undefined,
      status: status || undefined,
      include_inactive: includeInactive,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }),
    [q, department, district, session, status, includeInactive, page],
  );
  const key = useMemo(
    () => JSON.stringify({ ...params, refresh }),
    [params, refresh],
  );
  const { data, failed, retry } = useApi(
    () => listStudents(params),
    key,
  );
  const { data: departments } = useApi(listDepartments);
  const { data: districts } = useApi(listDistricts);

  const canCreate = user?.permissions.includes("students.create") ?? false;
  const canEdit = user?.permissions.includes("students.edit") ?? false;
  const showSensitive =
    data !== null && data.items.length > 0 && "phone" in data.items[0];

  function resetPage() {
    setPage(0);
  }

  async function handleSave(values: StudentFormValues) {
    if (formStudent === undefined) return;
    if (formStudent === null) {
      await createStudent(values);
    } else {
      await updateStudent(formStudent.id, values);
    }
    setFormStudent(undefined);
    setRefresh((n) => n + 1);
  }

  async function handleDeactivate() {
    if (deactivateTarget === null) return;
    setBusy(true);
    try {
      await deactivateStudent(deactivateTarget.id);
      setDeactivateTarget(null);
      setRefresh((n) => n + 1);
    } finally {
      setBusy(false);
    }
  }

  const totalPages =
    data === null ? 0 : Math.max(1, Math.ceil(data.total / PAGE_SIZE));

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="flex-1 text-2xl font-bold">{t.admin.students}</h2>
        {canCreate ? (
          <>
            <Button onClick={() => setFormStudent(null)}>
              {t.admin.addStudent}
            </Button>
            <Link href="/admin/students/import">
              <Button variant="outline">{t.admin.importStudents}</Button>
            </Link>
          </>
        ) : null}
        <Button
          variant="outline"
          disabled={data === null}
          onClick={() => exportStudents(params)}
        >
          {t.admin.exportCsv}
        </Button>
      </div>

      <Card>
        <CardContent className="flex flex-col gap-3 px-4 py-4">
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              resetPage();
            }}
            placeholder={t.admin.searchPlaceholder}
            className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
          />
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <select
              value={department}
              onChange={(e) => {
                setDepartment(e.target.value);
                resetPage();
              }}
              className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
            >
              <option value="">{t.admin.department}</option>
              {departments?.items.map((d) => (
                <option key={d.id} value={d.code ?? ""}>
                  {d.name}
                </option>
              ))}
            </select>
            <select
              value={district}
              onChange={(e) => {
                setDistrict(e.target.value);
                resetPage();
              }}
              className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
            >
              <option value="">{t.admin.district}</option>
              {districts?.items.map((d) => (
                <option key={d.id} value={d.name}>
                  {d.name}
                </option>
              ))}
            </select>
            <input
              value={session}
              onChange={(e) => {
                setSession(e.target.value);
                resetPage();
              }}
              placeholder={t.admin.session}
              className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
            />
            <select
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                resetPage();
              }}
              className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
            >
              <option value="">{t.admin.status}</option>
              <option value="current">{t.admin.current}</option>
              <option value="alumni">{t.admin.alumni}</option>
            </select>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={includeInactive}
              onChange={(e) => {
                setIncludeInactive(e.target.checked);
                resetPage();
              }}
              className="h-5 w-5"
            />
            {t.admin.inactive}
          </label>
        </CardContent>
      </Card>

      {failed ? (
        <ErrorState onRetry={retry} />
      ) : data === null ? (
        <LoadingState />
      ) : data.items.length === 0 ? (
        <EmptyState message={t.common.empty} />
      ) : (
        <Card>
          <CardContent className="px-0 py-0">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead>
                  <tr className="border-b border-line text-muted">
                    <th className="px-4 py-3 font-medium">{t.admin.fullName}</th>
                    <th className="px-4 py-3 font-medium">{t.admin.studentId}</th>
                    <th className="px-4 py-3 font-medium">{t.admin.department}</th>
                    <th className="px-4 py-3 font-medium">{t.admin.session}</th>
                    {showSensitive ? (
                      <>
                        <th className="px-4 py-3 font-medium">{t.admin.phone}</th>
                        <th className="px-4 py-3 font-medium">{t.admin.email}</th>
                      </>
                    ) : null}
                    <th className="px-4 py-3 font-medium">{t.admin.status}</th>
                    {canEdit ? (
                      <th className="px-4 py-3 font-medium">{t.admin.actions}</th>
                    ) : null}
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((row) => (
                    <tr key={row.id} className="border-b border-line last:border-0">
                      <td className="px-4 py-3">
                        <p className="font-medium">{row.full_name}</p>
                        {row.full_name_bn ? (
                          <p className="text-xs text-muted">{row.full_name_bn}</p>
                        ) : null}
                      </td>
                      <td className="px-4 py-3">
                        {row.university_student_id ?? "—"}
                      </td>
                      <td className="px-4 py-3">{row.department.code}</td>
                      <td className="px-4 py-3">{row.session}</td>
                      {showSensitive ? (
                        <>
                          <td className="px-4 py-3">{row.phone ?? "—"}</td>
                          <td className="px-4 py-3">{row.email ?? "—"}</td>
                        </>
                      ) : null}
                      <td className="px-4 py-3">
                        {row.is_active ? t.admin.active : t.admin.inactive}
                        {" · "}
                        {row.status === "alumni"
                          ? t.admin.alumniStatus
                          : t.admin.current}
                      </td>
                      {canEdit ? (
                        <td className="px-4 py-3">
                          <div className="flex gap-2">
                            <button
                              onClick={() => setFormStudent(row)}
                              className="font-medium text-navy underline"
                            >
                              {t.admin.editStudent}
                            </button>
                            {row.is_active ? (
                              <button
                                onClick={() => setDeactivateTarget(row)}
                                className="font-medium text-error underline"
                              >
                                {t.admin.deactivate}
                              </button>
                            ) : null}
                          </div>
                        </td>
                      ) : null}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {data !== null && data.total > 0 ? (
        <div className="flex items-center justify-between gap-2 text-sm">
          <span>
            {t.admin.showing} {page * PAGE_SIZE + 1}–
            {Math.min((page + 1) * PAGE_SIZE, data.total)} {t.admin.of}{" "}
            {data.total}
          </span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              disabled={page === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
            >
              {t.admin.previous}
            </Button>
            <Button
              variant="outline"
              disabled={page + 1 >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              {t.admin.next}
            </Button>
          </div>
        </div>
      ) : null}

      {formStudent !== undefined ? (
        <Modal
          title={
            formStudent === null ? t.admin.addStudent : t.admin.editStudent
          }
          onClose={() => setFormStudent(undefined)}
        >
          <StudentForm
            student={formStudent}
            onSave={handleSave}
            onCancel={() => setFormStudent(undefined)}
          />
        </Modal>
      ) : null}

      {deactivateTarget !== null ? (
        <Modal title={t.admin.deactivate} onClose={() => setDeactivateTarget(null)}>
          <p className="text-sm">{t.admin.deactivateConfirm}</p>
          <p className="mt-2 text-sm font-medium">
            {deactivateTarget.full_name} (
            {deactivateTarget.university_student_id ?? "—"})
          </p>
          <div className="mt-4 flex gap-2">
            <Button disabled={busy} onClick={handleDeactivate}>
              {t.admin.deactivate}
            </Button>
            <Button
              variant="outline"
              onClick={() => setDeactivateTarget(null)}
            >
              {t.admin.cancel}
            </Button>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}
