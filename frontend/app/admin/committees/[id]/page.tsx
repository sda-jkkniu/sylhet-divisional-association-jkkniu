/**Admin committee detail page (Phase 15 Step 3).

Positions (create / edit / delete) and members (assign a
student to a position, change position, remove). The 409
guards from Phase 12 are translated into plain Bangla and
English so an admin understands why an assignment failed.
*/

"use client";

import { useState, type FormEvent } from "react";
import { useParams } from "next/navigation";
import { useAuth } from "@/lib/auth/auth-context";
import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import { ApiError } from "@/lib/api/client";
import {
  assignMember,
  changeMemberPosition,
  createPosition,
  deletePosition,
  getCommittee,
  removeMember,
  updatePosition,
  type CommitteePosition,
  type PositionFormValues,
} from "@/lib/api/committees";
import { listStudents, type AdminStudent } from "@/lib/api/students";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";
import { Modal } from "@/components/admin/Modal";

function friendlyAssignError(err: unknown, t: ReturnType<typeof useLanguage>["t"]): string {
  if (!(err instanceof ApiError)) return t.common.loadError;
  const msg = err.message.toLowerCase();
  if (msg.includes("overlaps")) return t.admin.assignConflict;
  if (msg.includes("already full")) return t.admin.positionFull;
  if (msg.includes("inactive student")) return t.admin.inactiveStudent;
  if (msg.includes("already holds a position in this committee"))
    return t.admin.alreadyMember;
  return err.message;
}

const EMPTY_POSITION: PositionFormValues = {
  title: "",
  title_bn: "",
  max_members: "",
  sort_order: "0",
};

export default function AdminCommitteeDetailPage() {
  const params = useParams();
  const id = typeof params.id === "string" ? params.id : "";
  const { t, language } = useLanguage();
  const { user } = useAuth();
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [positionForm, setPositionForm] = useState<PositionFormValues>(EMPTY_POSITION);
  const [editingPosition, setEditingPosition] = useState<CommitteePosition | null>(null);
  const [deletePositionTarget, setDeletePositionTarget] =
    useState<CommitteePosition | null>(null);
  const [searchQ, setSearchQ] = useState("");
  const [searchResults, setSearchResults] = useState<AdminStudent[]>([]);
  const [selectedStudent, setSelectedStudent] = useState<AdminStudent | null>(null);
  const [assignPositionId, setAssignPositionId] = useState("");
  const [removeTarget, setRemoveTarget] = useState<{
    id: string;
    name: string;
  } | null>(null);

  const { data, failed, retry } = useApi(
    () => getCommittee(id),
    `${id}:${refresh}`,
  );

  const canManage = user?.permissions.includes("committees.manage") ?? false;

  function bump() {
    setRefresh((n) => n + 1);
  }

  async function run(action: () => Promise<unknown>, onDone?: () => void) {
    setError("");
    setBusy(true);
    try {
      await action();
      bump();
      onDone?.();
    } catch (err) {
      setError(friendlyAssignError(err, t));
    } finally {
      setBusy(false);
    }
  }

  async function handlePositionSubmit(event: FormEvent) {
    event.preventDefault();
    if (editingPosition === null) {
      await run(() => createPosition(id, positionForm), () =>
        setPositionForm(EMPTY_POSITION),
      );
    } else {
      await run(
        () => updatePosition(id, editingPosition.id, positionForm),
        () => {
          setEditingPosition(null);
          setPositionForm(EMPTY_POSITION);
        },
      );
    }
  }

  async function handleStudentSearch(event: FormEvent) {
    event.preventDefault();
    if (searchQ.trim() === "") return;
    setError("");
    try {
      const result = await listStudents({ q: searchQ.trim(), limit: 10 });
      setSearchResults(result.items);
      setSelectedStudent(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    }
  }

  async function handleAssign() {
    if (selectedStudent === null || assignPositionId === "") return;
    await run(
      () => assignMember(id, selectedStudent.id, assignPositionId),
      () => {
        setSelectedStudent(null);
        setSearchResults([]);
        setSearchQ("");
      },
    );
  }

  if (id === "") return <EmptyState message={t.common.empty} />;
  if (failed) return <ErrorState onRetry={retry} />;
  if (data === null) return <LoadingState />;

  const positions = data.positions ?? [];
  const members = data.members ?? [];

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-2xl font-bold">
        {language === "bn" && data.name_bn ? data.name_bn : data.name}
      </h2>
      <p className="text-sm text-muted">
        {data.committee_type} · {data.term_start} → {data.term_end}
        {data.is_current ? ` · ${t.admin.currentBadge}` : ""}
      </p>
      {error ? (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
          {error}
        </p>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>{t.admin.positions}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {positions.length === 0 ? (
            <EmptyState message={t.admin.noPositions} />
          ) : (
            <ul className="flex flex-col divide-y divide-border">
              {positions.map((pos) => (
                <li
                  key={pos.id}
                  className="flex flex-wrap items-center gap-2 py-3 first:pt-0 last:pb-0"
                >
                  <span className="flex-1 text-sm font-medium">
                    {pos.title}
                    {pos.title_bn ? ` (${pos.title_bn})` : ""} ·{" "}
                    {pos.members_count}
                    {pos.max_members !== null ? ` / ${pos.max_members}` : ""}{" "}
                    {t.admin.members}
                  </span>
                  {canManage ? (
                    <>
                      <button
                        onClick={() => {
                          setEditingPosition(pos);
                          setPositionForm({
                            title: pos.title,
                            title_bn: pos.title_bn ?? "",
                            max_members:
                              pos.max_members === null
                                ? ""
                                : String(pos.max_members),
                            sort_order: String(pos.sort_order),
                          });
                        }}
                        className="text-sm font-medium text-navy underline"
                      >
                        {t.admin.editPosition}
                      </button>
                      <button
                        onClick={() => setDeletePositionTarget(pos)}
                        className="text-sm font-medium text-error underline"
                      >
                        {t.admin.deletePosition}
                      </button>
                    </>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
          {canManage ? (
            <form
              onSubmit={handlePositionSubmit}
              className="flex flex-col gap-3 border-t border-line pt-4"
            >
              <p className="text-sm font-medium">
                {editingPosition === null
                  ? t.admin.addPosition
                  : t.admin.editPosition}
              </p>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <input
                  required
                  value={positionForm.title}
                  onChange={(e) =>
                    setPositionForm((p) => ({ ...p, title: e.target.value }))
                  }
                  placeholder={t.admin.positionTitle}
                  className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
                />
                <input
                  value={positionForm.title_bn}
                  onChange={(e) =>
                    setPositionForm((p) => ({ ...p, title_bn: e.target.value }))
                  }
                  placeholder={t.admin.fullNameBn}
                  className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
                />
                <input
                  type="number"
                  min={1}
                  value={positionForm.max_members}
                  onChange={(e) =>
                    setPositionForm((p) => ({
                      ...p,
                      max_members: e.target.value,
                    }))
                  }
                  placeholder={t.admin.maxMembers}
                  className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
                />
                <input
                  type="number"
                  value={positionForm.sort_order}
                  onChange={(e) =>
                    setPositionForm((p) => ({
                      ...p,
                      sort_order: e.target.value,
                    }))
                  }
                  placeholder={t.admin.sortOrder}
                  className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
                />
              </div>
              <div className="flex gap-2">
                <Button type="submit" disabled={busy}>
                  {t.admin.save}
                </Button>
                {editingPosition !== null ? (
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => {
                      setEditingPosition(null);
                      setPositionForm(EMPTY_POSITION);
                    }}
                  >
                    {t.admin.cancel}
                  </Button>
                ) : null}
              </div>
            </form>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{t.admin.members}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {members.length === 0 ? (
            <EmptyState message={t.admin.noMembers} />
          ) : (
            <ul className="flex flex-col divide-y divide-border">
              {members.map((member) => (
                <li
                  key={member.id}
                  className="flex flex-wrap items-center gap-2 py-3 first:pt-0 last:pb-0"
                >
                  <span className="flex-1 text-sm">
                    <strong>{member.student.full_name}</strong> —{" "}
                    {member.position.title}
                    {member.student.phone ? ` · ${member.student.phone}` : ""}
                  </span>
                  {canManage ? (
                    <>
                      <select
                        value={member.position.id}
                        onChange={(e) => {
                          if (e.target.value !== member.position.id) {
                            void run(() =>
                              changeMemberPosition(id, member.id, e.target.value),
                            );
                          }
                        }}
                        className="h-10 rounded-md border border-line bg-white px-2 text-sm"
                        aria-label={t.admin.changePosition}
                      >
                        {positions.map((pos) => (
                          <option key={pos.id} value={pos.id}>
                            {pos.title}
                          </option>
                        ))}
                      </select>
                      <button
                        onClick={() =>
                          setRemoveTarget({
                            id: member.id,
                            name: member.student.full_name,
                          })
                        }
                        className="text-sm font-medium text-error underline"
                      >
                        {t.admin.removeMember}
                      </button>
                    </>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
          {canManage && positions.length > 0 ? (
            <form
              onSubmit={handleStudentSearch}
              className="flex flex-col gap-3 border-t border-line pt-4"
            >
              <p className="text-sm font-medium">{t.admin.assignMember}</p>
              <div className="flex gap-2">
                <input
                  value={searchQ}
                  onChange={(e) => setSearchQ(e.target.value)}
                  placeholder={t.admin.searchStudent}
                  className="h-11 flex-1 rounded-md border border-line bg-white px-3 text-base"
                />
                <Button type="submit" variant="outline">
                  {t.admin.search}
                </Button>
              </div>
              {searchResults.length > 0 ? (
                <ul className="flex flex-col divide-y divide-border rounded-md border border-line">
                  {searchResults.map((student) => (
                    <li key={student.id}>
                      <button
                        type="button"
                        onClick={() => setSelectedStudent(student)}
                        className={`w-full px-3 py-2 text-left text-sm ${
                          selectedStudent?.id === student.id
                            ? "bg-green-light font-medium"
                            : ""
                        }`}
                      >
                        {student.full_name} (
                        {student.university_student_id ?? "—"})
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
              {selectedStudent !== null ? (
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    value={assignPositionId}
                    onChange={(e) => setAssignPositionId(e.target.value)}
                    className="h-11 rounded-md border border-line bg-white px-3 text-base"
                  >
                    <option value="">{t.admin.choosePosition}</option>
                    {positions.map((pos) => (
                      <option key={pos.id} value={pos.id}>
                        {pos.title}
                      </option>
                    ))}
                  </select>
                  <Button
                    type="button"
                    disabled={busy || assignPositionId === ""}
                    onClick={() => void handleAssign()}
                  >
                    {t.admin.assignMember}
                  </Button>
                </div>
              ) : null}
            </form>
          ) : null}
        </CardContent>
      </Card>

      {deletePositionTarget !== null ? (
        <Modal
          title={t.admin.deletePosition}
          onClose={() => setDeletePositionTarget(null)}
        >
          <p className="text-sm">{t.admin.deletePositionConfirm}</p>
          <p className="mt-2 text-sm font-medium">
            {deletePositionTarget.title}
          </p>
          <div className="mt-4 flex gap-2">
            <Button
              disabled={busy}
              onClick={() =>
                void run(
                  () => deletePosition(id, deletePositionTarget.id),
                  () => setDeletePositionTarget(null),
                )
              }
            >
              {t.admin.deletePosition}
            </Button>
            <Button
              variant="outline"
              onClick={() => setDeletePositionTarget(null)}
            >
              {t.admin.cancel}
            </Button>
          </div>
        </Modal>
      ) : null}

      {removeTarget !== null ? (
        <Modal
          title={t.admin.removeMember}
          onClose={() => setRemoveTarget(null)}
        >
          <p className="text-sm">{t.admin.removeMemberConfirm}</p>
          <p className="mt-2 text-sm font-medium">{removeTarget.name}</p>
          <div className="mt-4 flex gap-2">
            <Button
              disabled={busy}
              onClick={() =>
                void run(
                  () => removeMember(id, removeTarget.id),
                  () => setRemoveTarget(null),
                )
              }
            >
              {t.admin.removeMember}
            </Button>
            <Button variant="outline" onClick={() => setRemoveTarget(null)}>
              {t.admin.cancel}
            </Button>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}
