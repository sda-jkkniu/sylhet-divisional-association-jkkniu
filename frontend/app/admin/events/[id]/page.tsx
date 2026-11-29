/**Admin event detail page (Phase 15 Step 3).

Event info with the publishing lifecycle, the participant
list (privacy-shaped by the API), attendance marking,
admin registration of a student, and CSV export.
*/

"use client";

import { useState, type FormEvent } from "react";
import { useParams } from "next/navigation";
import { useAuth } from "@/lib/auth/auth-context";
import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import { ApiError } from "@/lib/api/client";
import {
  adminRegister,
  exportRegistrations,
  getEvent,
  listRegistrations,
  markAttended,
  updateEvent,
  type EventFormValues,
} from "@/lib/api/events";
import { listStudents, type AdminStudent } from "@/lib/api/students";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";
import { Modal } from "@/components/admin/Modal";
import { EventForm } from "@/components/admin/EventForm";

const NEXT_STATUSES: Record<string, { status: string; labelKey: string }[]> = {
  draft: [
    { status: "published", labelKey: "publish" },
    { status: "cancelled", labelKey: "cancelEvent" },
  ],
  published: [
    { status: "ongoing", labelKey: "startEvent" },
    { status: "completed", labelKey: "completeEvent" },
    { status: "cancelled", labelKey: "cancelEvent" },
  ],
  ongoing: [
    { status: "completed", labelKey: "completeEvent" },
    { status: "cancelled", labelKey: "cancelEvent" },
  ],
  completed: [],
  cancelled: [],
};

export default function AdminEventDetailPage() {
  const params = useParams();
  const id = typeof params.id === "string" ? params.id : "";
  const { t, language } = useLanguage();
  const { user } = useAuth();
  const [refresh, setRefresh] = useState(0);
  const [regStatus, setRegStatus] = useState("");
  const [regRefresh, setRegRefresh] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [searchQ, setSearchQ] = useState("");
  const [searchResults, setSearchResults] = useState<AdminStudent[]>([]);
  const [selectedStudent, setSelectedStudent] = useState<AdminStudent | null>(null);

  const { data, failed, retry } = useApi(
    () => getEvent(id),
    `${id}:${refresh}`,
  );
  const regs = useApi(
    () => listRegistrations(id, regStatus || undefined),
    `${id}:${regStatus}:${regRefresh}`,
  );

  const canEdit = user?.permissions.includes("events.edit") ?? false;
  const canView = user?.permissions.includes("events.view") ?? false;

  function bump() {
    setRefresh((n) => n + 1);
    setRegRefresh((n) => n + 1);
  }

  async function run(action: () => Promise<unknown>) {
    setError("");
    setBusy(true);
    try {
      await action();
      bump();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  async function handleSave(values: EventFormValues) {
    await updateEvent(id, values);
    setFormOpen(false);
    bump();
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

  if (id === "") return <EmptyState message={t.common.empty} />;
  if (failed) return <ErrorState onRetry={retry} />;
  if (data === null) return <LoadingState />;

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-2xl font-bold">
        {language === "bn" && data.title_bn ? data.title_bn : data.title}
      </h2>
      {error ? (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
          {error}
        </p>
      ) : null}

      <Card>
        <CardContent className="flex flex-col gap-2 px-4 py-4 text-sm">
          <p>
            {t.admin.status}: <strong>{data.status}</strong> · {t.admin.slug}:{" "}
            {data.slug}
          </p>
          <p>
            {t.admin.eventDate}: {new Date(data.event_date).toLocaleString()}
            {data.end_time
              ? ` → ${new Date(data.end_time).toLocaleString()}`
              : ""}
          </p>
          {data.location ? (
            <p>
              {t.admin.venue}: {data.location}
            </p>
          ) : null}
          <p>
            {data.registrations_count} {t.admin.participants}
            {data.max_participants !== null
              ? ` / ${data.max_participants} ${t.admin.seats}`
              : ""}{" "}
            · {t.admin.registrationOpen}:{" "}
            {data.registration_open ? t.admin.active : t.admin.inactive}
          </p>
          {data.description ? <p>{data.description}</p> : null}
          {data.description_bn ? <p>{data.description_bn}</p> : null}
        </CardContent>
      </Card>

      {canEdit ? (
        <Card>
          <CardHeader>
            <CardTitle>{t.admin.actions}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {(NEXT_STATUSES[data.status] ?? []).map((next) => (
              <Button
                key={next.status}
                variant="outline"
                disabled={busy}
                onClick={() => void run(() => updateEvent(id, { status: next.status }))}
              >
                {t.admin[next.labelKey as keyof typeof t.admin] as string}
              </Button>
            ))}
            <Button variant="outline" onClick={() => setFormOpen(true)}>
              {t.admin.editEvent}
            </Button>
          </CardContent>
        </Card>
      ) : null}

      {canView ? (
        <Card>
          <CardHeader>
            <CardTitle>
              {t.admin.participants} ({data.registrations_count})
            </CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={regStatus}
                onChange={(e) => setRegStatus(e.target.value)}
                className="h-11 rounded-md border border-line bg-white px-3 text-base"
              >
                <option value="">{t.admin.all}</option>
                <option value="registered">{t.admin.registered}</option>
                <option value="attended">{t.admin.attended}</option>
                <option value="cancelled">{t.admin.cancelled}</option>
              </select>
              <Button
                variant="outline"
                onClick={() => void exportRegistrations(id, data.slug)}
              >
                {t.admin.exportParticipants}
              </Button>
            </div>
            {regs.failed ? (
              <ErrorState onRetry={regs.retry} />
            ) : regs.data === null ? (
              <LoadingState />
            ) : regs.data.items.length === 0 ? (
              <EmptyState message={t.admin.noParticipants} />
            ) : (
              <ul className="flex flex-col divide-y divide-border">
                {regs.data.items.map((row) => (
                  <li
                    key={row.id}
                    className="flex flex-wrap items-center gap-2 py-3 first:pt-0 last:pb-0"
                  >
                    <span className="flex-1 text-sm">
                      <strong>{row.student.full_name}</strong>
                      {row.student.university_student_id
                        ? ` (${row.student.university_student_id})`
                        : ""}
                      {row.student.phone ? ` · ${row.student.phone}` : ""} ·{" "}
                      {row.status === "attended"
                        ? t.admin.attended
                        : row.status === "cancelled"
                          ? t.admin.cancelled
                          : t.admin.registered}
                    </span>
                    {canEdit && row.status === "registered" ? (
                      <Button
                        variant="outline"
                        disabled={busy}
                        onClick={() => void run(() => markAttended(id, row.id))}
                      >
                        {t.admin.markAttended}
                      </Button>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
            {canEdit ? (
              <form
                onSubmit={handleStudentSearch}
                className="flex flex-col gap-3 border-t border-line pt-4"
              >
                <p className="text-sm font-medium">{t.admin.addParticipant}</p>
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
                  <div>
                    <Button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        void run(() => adminRegister(id, selectedStudent.id))
                      }
                    >
                      {t.admin.addParticipant}
                    </Button>
                  </div>
                ) : null}
              </form>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      {formOpen ? (
        <Modal title={t.admin.editEvent} onClose={() => setFormOpen(false)}>
          <EventForm
            event={data}
            onSave={handleSave}
            onCancel={() => setFormOpen(false)}
          />
        </Modal>
      ) : null}
    </div>
  );
}
