/**Admin membership detail page (Phase 15 Step 2).

Application detail with the student's record, the private
documents (reviewers only), the status history timeline and
the review actions: approve (with the one-time temporary
password shown exactly once, with copy buttons), reject
with a reason, under-review, renew, suspend and reactivate.
*/

"use client";

import { useState } from "react";
import { useParams } from "next/navigation";
import { useAuth } from "@/lib/auth/auth-context";
import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import { ApiError } from "@/lib/api/client";
import {
  approveMembership,
  downloadDocument,
  getMembership,
  markUnderReview,
  reactivateMembership,
  rejectMembership,
  renewMembership,
  suspendMembership,
  type Membership,
} from "@/lib/api/memberships";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";
import { Modal } from "@/components/admin/Modal";

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    document.body.appendChild(area);
    area.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    area.remove();
    return ok;
  }
}

function CopyButton({
  text,
  label,
  copiedLabel,
}: {
  text: string;
  label: string;
  copiedLabel: string;
}) {
  const [copied, setCopied] = useState(false);
  return (
    <Button
      variant="outline"
      onClick={async () => {
        if (await copyText(text)) {
          setCopied(true);
          window.setTimeout(() => setCopied(false), 2000);
        }
      }}
    >
      {copied ? copiedLabel : label}
    </Button>
  );
}

export default function AdminMembershipDetailPage() {
  const params = useParams();
  const id = typeof params.id === "string" ? params.id : "";
  const { t } = useLanguage();
  const { user } = useAuth();
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [approveStage, setApproveStage] = useState<"none" | "confirm" | "done">(
    "none",
  );
  const [approved, setApproved] = useState<Membership | null>(null);
  const [reasonKind, setReasonKind] = useState<"reject" | "suspend" | "reactivate" | null>(
    null,
  );
  const [reason, setReason] = useState("");

  const { data, failed, retry } = useApi(
    () => getMembership(id),
    `${id}:${refresh}`,
  );

  const canReview = user?.permissions.includes("memberships.review") ?? false;

  async function run(action: () => Promise<Membership>) {
    setError("");
    setBusy(true);
    try {
      await action();
      setRefresh((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  async function handleApprove() {
    setError("");
    setBusy(true);
    try {
      const result = await approveMembership(id);
      setApproved(result);
      setApproveStage("done");
      setRefresh((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
      setApproveStage("none");
    } finally {
      setBusy(false);
    }
  }

  async function handleReasonSubmit() {
    if (reasonKind === null || reason.trim() === "") return;
    const text = reason.trim();
    setReasonKind(null);
    setReason("");
    if (reasonKind === "reject") {
      await run(() => rejectMembership(id, text));
    } else if (reasonKind === "suspend") {
      await run(() => suspendMembership(id, text));
    } else {
      await run(() => reactivateMembership(id, text));
    }
  }

  if (id === "") return <EmptyState message={t.common.empty} />;
  if (failed) return <ErrorState onRetry={retry} />;
  if (data === null) return <LoadingState />;

  const student = data.student;
  const reasonTitle =
    reasonKind === "reject"
      ? t.admin.rejectReason
      : reasonKind === "suspend"
        ? t.admin.suspend
        : t.admin.reactivate;

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-2xl font-bold">{student.full_name}</h2>
      {error ? (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
          {error}
        </p>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>{t.admin.membershipsTitle}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-2 text-sm">
          <p>
            {t.admin.applicationId}: <strong>{data.application_id}</strong>
          </p>
          <p>
            {t.admin.membershipId}: <strong>{data.membership_number ?? "—"}</strong>
          </p>
          <p>
            {t.admin.status}: <strong>{data.status}</strong>
          </p>
          <p>
            {t.admin.appliedOn}:{" "}
            {new Date(data.applied_at).toLocaleDateString()}
          </p>
          {data.valid_from ? (
            <p>
              {t.admin.validFrom}: {new Date(data.valid_from).toLocaleDateString()} ·{" "}
              {t.admin.validUntil}:{" "}
              {data.valid_until
                ? new Date(data.valid_until).toLocaleDateString()
                : "—"}
            </p>
          ) : null}
          {data.rejection_reason ? (
            <p>
              {t.admin.rejectionReason}: {data.rejection_reason}
            </p>
          ) : null}
          <p>
            {t.admin.studentId}:{" "}
            {student.university_student_id ?? "—"} · {t.admin.department}:{" "}
            {student.department.code} · {t.admin.session}: {student.session}
          </p>
          {student.phone ? (
            <p>
              {t.admin.phone}: {student.phone} · {t.admin.email}:{" "}
              {student.email ?? "—"}
            </p>
          ) : null}
        </CardContent>
      </Card>

      {canReview ? (
        <Card>
          <CardHeader>
            <CardTitle>{t.admin.actions}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {data.status === "pending" || data.status === "under_review" ? (
              <>
                <Button disabled={busy} onClick={() => setApproveStage("confirm")}>
                  {t.admin.approve}
                </Button>
                <Button
                  variant="outline"
                  disabled={busy}
                  onClick={() => setReasonKind("reject")}
                >
                  {t.admin.reject}
                </Button>
              </>
            ) : null}
            {data.status === "pending" ? (
              <Button
                variant="outline"
                disabled={busy}
                onClick={() => void run(() => markUnderReview(id))}
              >
                {t.admin.underReview}
              </Button>
            ) : null}
            {data.status === "active" || data.status === "expired" ? (
              <Button
                variant="outline"
                disabled={busy}
                onClick={() => void run(() => renewMembership(id))}
              >
                {t.admin.renew}
              </Button>
            ) : null}
            {data.status === "active" ? (
              <Button
                variant="outline"
                disabled={busy}
                onClick={() => setReasonKind("suspend")}
              >
                {t.admin.suspend}
              </Button>
            ) : null}
            {data.status === "suspended" ? (
              <Button
                disabled={busy}
                onClick={() => setReasonKind("reactivate")}
              >
                {t.admin.reactivate}
              </Button>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>{t.admin.documents}</CardTitle>
        </CardHeader>
        <CardContent>
          {data.documents === undefined || data.documents.length === 0 ? (
            <EmptyState message={t.admin.noDocuments} />
          ) : (
            <ul className="flex flex-col gap-3">
              {data.documents.map((doc) => (
                <li
                  key={doc.id}
                  className="flex flex-wrap items-center gap-2 text-sm"
                >
                  <span className="flex-1">
                    {doc.document_type} — {doc.file_name} (
                    {(doc.file_size / 1024).toFixed(0)} KB)
                  </span>
                  {canReview ? (
                    <Button
                      variant="outline"
                      onClick={() => void downloadDocument(id, doc)}
                    >
                      {t.admin.download}
                    </Button>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{t.admin.history}</CardTitle>
        </CardHeader>
        <CardContent>
          {data.history === undefined || data.history.length === 0 ? (
            <EmptyState message={t.common.empty} />
          ) : (
            <ul className="flex flex-col divide-y divide-border">
              {data.history.map((row, index) => (
                <li key={index} className="py-3 first:pt-0 last:pb-0">
                  <p className="text-sm font-medium">
                    {row.old_status ?? "—"} → {row.new_status}
                  </p>
                  <p className="text-xs text-muted">
                    {new Date(row.created_at).toLocaleString()}
                    {row.note ? ` · ${row.note}` : ""}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {approveStage === "confirm" ? (
        <Modal
          title={t.admin.approve}
          onClose={() => setApproveStage("none")}
        >
          <p className="text-sm">{t.admin.approveConfirm}</p>
          <div className="mt-4 flex gap-2">
            <Button disabled={busy} onClick={() => void handleApprove()}>
              {t.admin.approve}
            </Button>
            <Button variant="outline" onClick={() => setApproveStage("none")}>
              {t.admin.cancel}
            </Button>
          </div>
        </Modal>
      ) : null}

      {approveStage === "done" && approved !== null ? (
        <Modal
          title={
            approved.temporary_password
              ? t.admin.tempPasswordTitle
              : t.admin.existingAccountTitle
          }
          onClose={() => setApproveStage("none")}
        >
          {approved.temporary_password ? (
            <p className="rounded-md bg-warning-light px-3 py-2 text-sm font-medium text-warning">
              {t.admin.tempPasswordWarning}
            </p>
          ) : (
            <p className="rounded-md bg-page px-3 py-2 text-sm font-medium">
              {t.admin.existingAccountNote}
            </p>
          )}
          <div className="mt-4 flex flex-col gap-3 text-sm">
            <p>
              {t.admin.membershipId}:{" "}
              <strong>{approved.membership_number ?? "—"}</strong>
            </p>
            <p>
              {t.admin.email}: <strong>{approved.user_email ?? "—"}</strong>
            </p>
            {approved.temporary_password ? (
              <p>
                {t.admin.copyPassword}:{" "}
                <code className="rounded bg-page px-2 py-1 font-mono text-base">
                  {approved.temporary_password}
                </code>
              </p>
            ) : null}
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            {approved.temporary_password ? (
              <CopyButton
                text={approved.temporary_password}
                label={t.admin.copyPassword}
                copiedLabel={t.admin.copied}
              />
            ) : null}
            {approved.membership_number ? (
              <CopyButton
                text={approved.membership_number}
                label={t.admin.copyMembershipId}
                copiedLabel={t.admin.copied}
              />
            ) : null}
            <Button variant="outline" onClick={() => setApproveStage("none")}>
              {t.admin.close}
            </Button>
          </div>
        </Modal>
      ) : null}

      {reasonKind !== null ? (
        <Modal title={reasonTitle} onClose={() => setReasonKind(null)}>
          <label className="flex flex-col gap-1.5">
            <span className="text-sm font-medium">{t.admin.reasonLabel}</span>
            <textarea
              required
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder={t.admin.reasonPlaceholder}
              className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
              rows={3}
            />
          </label>
          <div className="mt-4 flex gap-2">
            <Button
              disabled={busy || reason.trim() === ""}
              onClick={() => void handleReasonSubmit()}
            >
              {reasonTitle}
            </Button>
            <Button variant="outline" onClick={() => setReasonKind(null)}>
              {t.admin.cancel}
            </Button>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}
