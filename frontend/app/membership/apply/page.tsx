/**Public membership application — 5-step form (Phase 16 Step 1).

Step 1 personal, Step 2 academic, Step 3 address, Step 4
two mandatory private documents, Step 5 OD-08 privacy
consents + review + submit. Wired to the Phase 11
``POST /api/v1/memberships/apply`` (multipart, 5/hour/IP).
On success the application number is shown prominently —
it is the key for the status page.
*/

"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useLanguage } from "@/lib/i18n/language-context";
import { ApiError } from "@/lib/api/client";
import { useApi } from "@/lib/api/use-api";
import {
  listDepartments,
  listDistricts,
  type ReferenceItem,
} from "@/lib/api/public";
import {
  applyForMembership,
  type ApplyResponse,
} from "@/lib/api/memberships";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { ErrorState, LoadingState } from "@/components/common/states";

const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const ALLOWED_EXTENSIONS = [".pdf", ".jpg", ".jpeg", ".png", ".webp"];
const MAX_FILE_BYTES = 5 * 1024 * 1024;
const STEPS = [1, 2, 3, 4, 5];

function validFile(file: File | null): boolean {
  if (file === null) return false;
  const name = file.name.toLowerCase();
  return (
    ALLOWED_EXTENSIONS.some((ext) => name.endsWith(ext)) &&
    file.size <= MAX_FILE_BYTES
  );
}

export default function MembershipApplyPage() {
  const { t } = useLanguage();
  const f = t.applyForm;
  const [step, setStep] = useState(1);
  const [fullName, setFullName] = useState("");
  const [fullNameBn, setFullNameBn] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [departmentCode, setDepartmentCode] = useState("");
  const [session, setSession] = useState("");
  const [studentId, setStudentId] = useState("");
  const [studentStatus, setStudentStatus] = useState("current");
  const [districtName, setDistrictName] = useState("");
  const [upazila, setUpazila] = useState("");
  const [currentAddress, setCurrentAddress] = useState("");
  const [permanentAddress, setPermanentAddress] = useState("");
  const [studentIdFile, setStudentIdFile] = useState<File | null>(null);
  const [addressProofFile, setAddressProofFile] = useState<File | null>(null);
  const [directoryConsent, setDirectoryConsent] = useState(false);
  const [photoConsent, setPhotoConsent] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ApplyResponse | null>(null);

  const districts = useApi(() => listDistricts(), "apply-districts");
  const departments = useApi(() => listDepartments(), "apply-departments");

  function stepError(): string {
    if (step === 1) {
      if (!fullName.trim()) return f.required;
      if (email.trim() && !EMAIL_PATTERN.test(email.trim())) {
        return f.invalidEmail;
      }
    }
    if (step === 2) {
      if (!departmentCode || !session.trim() || !studentId.trim()) {
        return f.required;
      }
    }
    if (step === 3) {
      if (!districtName) return f.required;
    }
    if (step === 4) {
      if (!validFile(studentIdFile) || !validFile(addressProofFile)) {
        return f.invalidFile;
      }
    }
    return "";
  }

  function nextStep() {
    const message = stepError();
    if (message) {
      setError(message);
      return;
    }
    setError("");
    setStep((s) => Math.min(5, s + 1));
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError("");
    const form = new FormData();
    form.append("full_name", fullName.trim());
    if (fullNameBn.trim()) form.append("full_name_bn", fullNameBn.trim());
    form.append("department_code", departmentCode);
    form.append("session", session.trim());
    form.append("district_name", districtName);
    if (upazila.trim()) form.append("upazila", upazila.trim());
    form.append("university_student_id", studentId.trim());
    if (phone.trim()) form.append("phone", phone.trim());
    if (email.trim()) form.append("email", email.trim());
    if (currentAddress.trim()) {
      form.append("current_address", currentAddress.trim());
    }
    if (permanentAddress.trim()) {
      form.append("permanent_address", permanentAddress.trim());
    }
    form.append("status", studentStatus);
    form.append("public_directory_consent", String(directoryConsent));
    form.append("profile_photo_consent", String(photoConsent));
    if (studentIdFile) form.append("student_id_document", studentIdFile);
    if (addressProofFile) {
      form.append("address_proof_document", addressProofFile);
    }
    setBusy(true);
    try {
      const response = await applyForMembership(form);
      setResult(response);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  const inputCls =
    "h-11 w-full rounded-md border border-line bg-white px-3 text-base";
  const labelCls = "flex flex-col gap-1.5";
  const labelTextCls = "text-sm font-medium";
  const stepTitles = [
    f.step1Title,
    f.step2Title,
    f.step3Title,
    f.step4Title,
    f.step5Title,
  ];

  if (districts.failed || departments.failed) {
    return (
      <main className="mx-auto w-full max-w-2xl flex-1 px-4 py-10 md:px-6">
        <ErrorState
          onRetry={() => {
            districts.retry();
            departments.retry();
          }}
        />
      </main>
    );
  }
  if (districts.data === null || departments.data === null) {
    return (
      <main className="mx-auto w-full max-w-2xl flex-1 px-4 py-10 md:px-6">
        <LoadingState />
      </main>
    );
  }

  return (
    <main className="mx-auto w-full max-w-2xl flex-1 px-4 py-10 md:px-6">
      <h1 className="text-3xl font-bold text-navy">{f.title}</h1>

      {result !== null ? (
        <Card className="mt-6">
          <CardContent className="flex flex-col gap-3 px-4 py-6">
            <p className="text-base font-medium text-green">{f.success}</p>
            <p className="text-sm text-muted">{f.successNote}</p>
            <p className="text-lg font-bold">
              {f.applicationNumber}: {result.application_id}
            </p>
            <div>
              <Link href="/membership/status">
                <Button>{f.checkStatus}</Button>
              </Link>
            </div>
          </CardContent>
        </Card>
      ) : (
        <>
          <div className="mt-4 flex gap-2">
            {STEPS.map((n) => (
              <span
                key={n}
                className={`flex h-8 w-8 items-center justify-center rounded-full text-sm font-bold ${
                  n === step
                    ? "bg-navy text-white"
                    : n < step
                      ? "bg-green text-white"
                      : "border border-line bg-white"
                }`}
              >
                {n}
              </span>
            ))}
          </div>
          <p className="mt-3 text-lg font-semibold">{stepTitles[step - 1]}</p>

          <Card className="mt-4">
            <CardContent className="px-4 py-6">
              <form onSubmit={handleSubmit} className="flex flex-col gap-4">
                {error ? (
                  <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
                    {error}
                  </p>
                ) : null}

                {step === 1 ? (
                  <>
                    <label className={labelCls}>
                      <span className={labelTextCls}>{f.fullName} *</span>
                      <input
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        className={inputCls}
                        maxLength={150}
                      />
                    </label>
                    <label className={labelCls}>
                      <span className={labelTextCls}>{f.fullNameBn}</span>
                      <input
                        value={fullNameBn}
                        onChange={(e) => setFullNameBn(e.target.value)}
                        className={inputCls}
                        maxLength={150}
                      />
                    </label>
                    <label className={labelCls}>
                      <span className={labelTextCls}>{f.phone}</span>
                      <input
                        value={phone}
                        onChange={(e) => setPhone(e.target.value)}
                        className={inputCls}
                        maxLength={20}
                      />
                    </label>
                    <label className={labelCls}>
                      <span className={labelTextCls}>{f.email}</span>
                      <input
                        type="email"
                        value={email}
                        onChange={(e) => setEmail(e.target.value)}
                        className={inputCls}
                        maxLength={255}
                      />
                    </label>
                  </>
                ) : null}

                {step === 2 ? (
                  <>
                    <label className={labelCls}>
                      <span className={labelTextCls}>{f.department} *</span>
                      <select
                        value={departmentCode}
                        onChange={(e) => setDepartmentCode(e.target.value)}
                        className={inputCls}
                      >
                        <option value="">{f.department}</option>
                        {departments.data.items.map((d: ReferenceItem) => (
                          <option key={d.id} value={d.code ?? d.name}>
                            {d.name}
                            {d.code ? ` (${d.code})` : ""}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className={labelCls}>
                      <span className={labelTextCls}>{f.session} *</span>
                      <input
                        value={session}
                        onChange={(e) => setSession(e.target.value)}
                        className={inputCls}
                        maxLength={20}
                        placeholder="2022-23"
                      />
                    </label>
                    <label className={labelCls}>
                      <span className={labelTextCls}>{f.studentId} *</span>
                      <input
                        value={studentId}
                        onChange={(e) => setStudentId(e.target.value)}
                        className={inputCls}
                        maxLength={50}
                      />
                    </label>
                    <label className={labelCls}>
                      <span className={labelTextCls}>{f.studentStatus}</span>
                      <select
                        value={studentStatus}
                        onChange={(e) => setStudentStatus(e.target.value)}
                        className={inputCls}
                      >
                        <option value="current">{f.current}</option>
                        <option value="alumni">{f.alumni}</option>
                      </select>
                    </label>
                  </>
                ) : null}

                {step === 3 ? (
                  <>
                    <label className={labelCls}>
                      <span className={labelTextCls}>{f.district} *</span>
                      <select
                        value={districtName}
                        onChange={(e) => setDistrictName(e.target.value)}
                        className={inputCls}
                      >
                        <option value="">{f.district}</option>
                        {districts.data.items.map((d: ReferenceItem) => (
                          <option key={d.id} value={d.name}>
                            {d.name}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className={labelCls}>
                      <span className={labelTextCls}>{f.upazila}</span>
                      <input
                        value={upazila}
                        onChange={(e) => setUpazila(e.target.value)}
                        className={inputCls}
                        maxLength={100}
                      />
                    </label>
                    <label className={labelCls}>
                      <span className={labelTextCls}>{f.currentAddress}</span>
                      <textarea
                        value={currentAddress}
                        onChange={(e) => setCurrentAddress(e.target.value)}
                        className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
                        rows={2}
                      />
                    </label>
                    <label className={labelCls}>
                      <span className={labelTextCls}>
                        {f.permanentAddress}
                      </span>
                      <textarea
                        value={permanentAddress}
                        onChange={(e) => setPermanentAddress(e.target.value)}
                        className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
                        rows={2}
                      />
                    </label>
                  </>
                ) : null}

                {step === 4 ? (
                  <>
                    <label className={labelCls}>
                      <span className={labelTextCls}>{f.studentIdDoc} *</span>
                      <input
                        type="file"
                        accept=".pdf,.jpg,.jpeg,.png,.webp"
                        onChange={(e) =>
                          setStudentIdFile(e.target.files?.[0] ?? null)
                        }
                        className="w-full text-sm"
                      />
                      {studentIdFile ? (
                        <span className="text-sm text-muted">
                          {studentIdFile.name}
                        </span>
                      ) : null}
                    </label>
                    <label className={labelCls}>
                      <span className={labelTextCls}>
                        {f.addressProofDoc} *
                      </span>
                      <input
                        type="file"
                        accept=".pdf,.jpg,.jpeg,.png,.webp"
                        onChange={(e) =>
                          setAddressProofFile(e.target.files?.[0] ?? null)
                        }
                        className="w-full text-sm"
                      />
                      {addressProofFile ? (
                        <span className="text-sm text-muted">
                          {addressProofFile.name}
                        </span>
                      ) : null}
                    </label>
                  </>
                ) : null}

                {step === 5 ? (
                  <>
                    <div className="rounded-md border border-line bg-white px-3 py-3 text-sm">
                      <p>
                        <strong>{f.fullName}:</strong> {fullName}
                      </p>
                      <p>
                        <strong>{f.department}:</strong> {departmentCode}
                      </p>
                      <p>
                        <strong>{f.session}:</strong> {session}
                      </p>
                      <p>
                        <strong>{f.studentId}:</strong> {studentId}
                      </p>
                      <p>
                        <strong>{f.district}:</strong> {districtName}
                      </p>
                    </div>
                    <label className="flex items-start gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={directoryConsent}
                        onChange={(e) => setDirectoryConsent(e.target.checked)}
                        className="mt-0.5 h-5 w-5"
                      />
                      {f.publicDirectoryConsent}
                    </label>
                    <label className="flex items-start gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={photoConsent}
                        onChange={(e) => setPhotoConsent(e.target.checked)}
                        className="mt-0.5 h-5 w-5"
                      />
                      {f.profilePhotoConsent}
                    </label>
                  </>
                ) : null}

                <div className="flex gap-2">
                  {step > 1 ? (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={() => {
                        setError("");
                        setStep((s) => Math.max(1, s - 1));
                      }}
                    >
                      {f.back}
                    </Button>
                  ) : null}
                  {step < 5 ? (
                    <Button type="button" onClick={nextStep}>
                      {f.next}
                    </Button>
                  ) : (
                    <Button type="submit" disabled={busy}>
                      {busy ? f.submitting : f.submit}
                    </Button>
                  )}
                </div>
              </form>
            </CardContent>
          </Card>
        </>
      )}
    </main>
  );
}
