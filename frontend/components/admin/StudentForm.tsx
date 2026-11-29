/**Create / edit student form (Phase 15 Step 2).

Used inside a modal on the students page. Department and
district come from the public reference endpoints (they
carry the UUIDs the API needs). On save, the parent decides
between create and update.
*/

"use client";

import { useState, type FormEvent } from "react";
import { useLanguage } from "@/lib/i18n/language-context";
import { ApiError } from "@/lib/api/client";
import { listDepartments, listDistricts } from "@/lib/api/public";
import { useApi } from "@/lib/api/use-api";
import type { AdminStudent, StudentFormValues } from "@/lib/api/students";
import { Button } from "@/components/ui/button";

const EMPTY: StudentFormValues = {
  full_name: "",
  full_name_bn: "",
  department_id: "",
  session: "",
  district_id: "",
  upazila: "",
  university_student_id: "",
  phone: "",
  email: "",
  current_address: "",
  permanent_address: "",
  status: "current",
  public_directory_consent: false,
  profile_photo_consent: false,
};

function valuesFrom(student: AdminStudent | null): StudentFormValues {
  if (student === null) return EMPTY;
  return {
    full_name: student.full_name,
    full_name_bn: student.full_name_bn ?? "",
    department_id: "",
    session: student.session,
    district_id: "",
    upazila: student.upazila ?? "",
    university_student_id: student.university_student_id ?? "",
    phone: student.phone ?? "",
    email: student.email ?? "",
    current_address: student.current_address ?? "",
    permanent_address: student.permanent_address ?? "",
    status: student.status,
    public_directory_consent: student.public_directory_consent ?? false,
    profile_photo_consent: student.profile_photo_consent ?? false,
  };
}

export function StudentForm({
  student,
  onSave,
  onCancel,
}: {
  student: AdminStudent | null;
  onSave: (values: StudentFormValues) => Promise<void>;
  onCancel: () => void;
}) {
  const { t } = useLanguage();
  const { data: departments } = useApi(listDepartments);
  const { data: districts } = useApi(listDistricts);
  const [values, setValues] = useState<StudentFormValues>(() =>
    valuesFrom(student),
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Editing: the list shape carries department code and district
  // name only, so resolve them to the UUIDs the API needs.
  // Derived during render (no setState-in-effect).
  const resolvedDepartmentId =
    values.department_id ||
    (student === null
      ? ""
      : (departments?.items.find((d) => d.code === student.department.code)
          ?.id ?? ""));
  const resolvedDistrictId =
    values.district_id ||
    (student === null || !student.district
      ? ""
      : (districts?.items.find((d) => d.name === student.district?.name)
          ?.id ?? ""));

  function set<K extends keyof StudentFormValues>(key: K, value: StudentFormValues[K]) {
    setValues((prev) => ({ ...prev, [key]: value }));
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await onSave({
        ...values,
        department_id: resolvedDepartmentId,
        district_id: resolvedDistrictId,
      });
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : t.common.loadError,
      );
    } finally {
      setBusy(false);
    }
  }

  const inputCls =
    "h-11 w-full rounded-md border border-line bg-white px-3 text-base";
  const labelCls = "flex flex-col gap-1.5";
  const labelTextCls = "text-sm font-medium";

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-4">
      {error ? (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
          {error}
        </p>
      ) : null}
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.fullName} *</span>
        <input
          required
          value={values.full_name}
          onChange={(e) => set("full_name", e.target.value)}
          className={inputCls}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.fullNameBn}</span>
        <input
          value={values.full_name_bn}
          onChange={(e) => set("full_name_bn", e.target.value)}
          className={inputCls}
        />
      </label>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <label className={labelCls}>
          <span className={labelTextCls}>{t.admin.department} *</span>
          <select
            required
            value={resolvedDepartmentId}
            onChange={(e) => set("department_id", e.target.value)}
            className={inputCls}
          >
            <option value="">{t.admin.department}</option>
            {departments?.items.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name} ({d.code})
              </option>
            ))}
          </select>
        </label>
        <label className={labelCls}>
          <span className={labelTextCls}>{t.admin.session} *</span>
          <input
            required
            placeholder="2020-21"
            value={values.session}
            onChange={(e) => set("session", e.target.value)}
            className={inputCls}
          />
        </label>
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <label className={labelCls}>
          <span className={labelTextCls}>{t.admin.district} *</span>
          <select
            required
            value={resolvedDistrictId}
            onChange={(e) => set("district_id", e.target.value)}
            className={inputCls}
          >
            <option value="">{t.admin.district}</option>
            {districts?.items.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        </label>
        <label className={labelCls}>
          <span className={labelTextCls}>{t.admin.upazila}</span>
          <input
            value={values.upazila}
            onChange={(e) => set("upazila", e.target.value)}
            className={inputCls}
          />
        </label>
      </div>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.studentId} *</span>
        <input
          required
          value={values.university_student_id}
          onChange={(e) => set("university_student_id", e.target.value)}
          className={inputCls}
        />
      </label>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <label className={labelCls}>
          <span className={labelTextCls}>{t.admin.phone}</span>
          <input
            value={values.phone}
            onChange={(e) => set("phone", e.target.value)}
            className={inputCls}
          />
        </label>
        <label className={labelCls}>
          <span className={labelTextCls}>{t.admin.email}</span>
          <input
            type="email"
            value={values.email}
            onChange={(e) => set("email", e.target.value)}
            className={inputCls}
          />
        </label>
      </div>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.currentAddress}</span>
        <textarea
          value={values.current_address}
          onChange={(e) => set("current_address", e.target.value)}
          className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
          rows={2}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.permanentAddress}</span>
        <textarea
          value={values.permanent_address}
          onChange={(e) => set("permanent_address", e.target.value)}
          className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
          rows={2}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.status}</span>
        <select
          value={values.status}
          onChange={(e) => set("status", e.target.value)}
          className={inputCls}
        >
          <option value="current">{t.admin.current}</option>
          <option value="alumni">{t.admin.alumni}</option>
        </select>
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={values.public_directory_consent}
          onChange={(e) => set("public_directory_consent", e.target.checked)}
          className="h-5 w-5"
        />
        {t.admin.publicDirectoryConsent}
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={values.profile_photo_consent}
          onChange={(e) => set("profile_photo_consent", e.target.checked)}
          className="h-5 w-5"
        />
        {t.admin.profilePhotoConsent}
      </label>
      <div className="flex gap-2">
        <Button type="submit" disabled={busy}>
          {busy ? t.admin.saving : t.admin.save}
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          {t.admin.cancel}
        </Button>
      </div>
    </form>
  );
}
