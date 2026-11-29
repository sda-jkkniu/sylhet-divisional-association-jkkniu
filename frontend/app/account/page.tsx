/**Member profile page (Phase 15 Step 2, OD-09).

The logged-in Member sees their own student record. Only
the five OD-09 fields are editable (phone, email, current
address, public directory consent, profile photo consent);
verified fields stay read-only. An account with no linked
student (e.g. the Super Admin) sees a note instead.
*/

"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useLanguage } from "@/lib/i18n/language-context";
import { ApiError } from "@/lib/api/client";
import { getMyProfile, updateMyProfile } from "@/lib/api/member";
import type { AdminStudent } from "@/lib/api/students";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";

export default function MyProfilePage() {
  const { t } = useLanguage();
  const [profile, setProfile] = useState<AdminStudent | null>(null);
  const [notLinked, setNotLinked] = useState(false);
  const [failed, setFailed] = useState(false);
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [currentAddress, setCurrentAddress] = useState("");
  const [publicConsent, setPublicConsent] = useState(false);
  const [photoConsent, setPhotoConsent] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    getMyProfile()
      .then((result) => {
        if (cancelled) return;
        setProfile(result);
        setPhone(result.phone ?? "");
        setEmail(result.email ?? "");
        setCurrentAddress(result.current_address ?? "");
        setPublicConsent(result.public_directory_consent ?? false);
        setPhotoConsent(result.profile_photo_consent ?? false);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 404) {
          setNotLinked(true);
        } else {
          setFailed(true);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setSaved(false);
    setBusy(true);
    try {
      const result = await updateMyProfile({
        phone: phone || null,
        email: email || null,
        current_address: currentAddress || null,
        public_directory_consent: publicConsent,
        profile_photo_consent: photoConsent,
      });
      setProfile(result);
      setSaved(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  if (failed) return <ErrorState onRetry={() => window.location.reload()} />;
  if (notLinked) {
    return (
      <div className="flex flex-col gap-4">
        <h2 className="text-2xl font-bold">{t.admin.myProfile}</h2>
        <EmptyState message={t.auth.loginRequired} />
      </div>
    );
  }
  if (profile === null) return <LoadingState />;

  const inputCls =
    "h-11 w-full rounded-md border border-line bg-white px-3 text-base";

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-2xl font-bold">{t.admin.myProfile}</h2>
      {saved ? (
        <p className="rounded-md bg-green-light px-3 py-2 text-sm font-medium text-green">
          {t.admin.profileSaved}
        </p>
      ) : null}
      {error ? (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
          {error}
        </p>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>{profile.full_name}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-2 text-sm">
          {profile.full_name_bn ? <p>{profile.full_name_bn}</p> : null}
          <p>
            {t.admin.studentId}:{" "}
            {profile.university_student_id ?? "—"} · {t.admin.department}:{" "}
            {profile.department.code} · {t.admin.session}: {profile.session}
          </p>
          <p>
            {t.admin.district}: {profile.district?.name ?? "—"}
            {profile.upazila ? ` · ${profile.upazila}` : ""}
          </p>
          <p>
            {t.admin.status}:{" "}
            {profile.status === "alumni"
              ? t.admin.alumniStatus
              : t.admin.current}
          </p>
          <p className="text-muted">{t.admin.verifiedLocked}</p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{t.admin.saveProfile}</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <label className="flex flex-col gap-1.5">
              <span className="text-sm font-medium">{t.admin.phone}</span>
              <input
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-sm font-medium">{t.admin.email}</span>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className={inputCls}
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-sm font-medium">
                {t.admin.currentAddress}
              </span>
              <textarea
                value={currentAddress}
                onChange={(e) => setCurrentAddress(e.target.value)}
                className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
                rows={2}
              />
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={publicConsent}
                onChange={(e) => setPublicConsent(e.target.checked)}
                className="h-5 w-5"
              />
              {t.admin.publicDirectoryConsent}
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={photoConsent}
                onChange={(e) => setPhotoConsent(e.target.checked)}
                className="h-5 w-5"
              />
              {t.admin.profilePhotoConsent}
            </label>
            <div>
              <Button type="submit" disabled={busy}>
                {busy ? t.admin.saving : t.admin.saveProfile}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
