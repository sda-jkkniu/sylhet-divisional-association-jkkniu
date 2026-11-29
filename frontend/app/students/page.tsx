"use client";

import { useState } from "react";
import { useLanguage } from "@/lib/i18n/language-context";
import { listDepartments, listStudents } from "@/lib/api/public";
import { useApi } from "@/lib/api/use-api";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/states";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";

// Shared student directory — used by /students (current) and
// /alumni (alumni). Data comes from /api/v1/public/students; only
// consenting students are ever returned by the backend.
export function StudentDirectory({ status }: { status: "current" | "alumni" }) {
  const { language, t } = useLanguage();
  const [department, setDepartment] = useState("");
  const { data: departments } = useApi(() => listDepartments());
  const { data, failed, retry } = useApi(
    () =>
      listStudents({
        department: department === "" ? undefined : department,
        status,
        limit: 50,
      }),
    `${department}|${status}`,
  );

  return (
    <>
      <div className="mb-6 flex flex-wrap items-center gap-3">
        <label htmlFor="department-filter" className="text-sm font-medium">
          {language === "bn" ? "বিভাগ" : "Department"}
        </label>
        <select
          id="department-filter"
          value={department}
          onChange={(event) => setDepartment(event.target.value)}
          className="h-11 min-w-44 rounded-md border border-line bg-white px-3 text-base"
        >
          <option value="">
            {language === "bn" ? "সব বিভাগ" : "All departments"}
          </option>
          {departments?.items.map((item) => (
            <option key={item.code ?? item.id} value={item.code ?? ""}>
              {language === "bn" && item.name_bn ? item.name_bn : item.name}
            </option>
          ))}
        </select>
      </div>
      {data === null && !failed ? (
        <LoadingState />
      ) : failed ? (
        <ErrorState onRetry={retry} />
      ) : data !== null && data.items.length === 0 ? (
        <EmptyState message={t.common.empty} />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {data?.items.map((student) => (
            <Card key={student.id}>
              <CardContent className="flex flex-col gap-2 pt-6">
                <p className="text-base font-semibold text-navy">
                  {student.full_name}
                </p>
                {student.full_name_bn ? (
                  <p className="text-sm text-muted">{student.full_name_bn}</p>
                ) : null}
                <p className="text-sm text-muted">
                  {student.department} · {student.session}
                </p>
                {student.committee_position ? (
                  <Badge variant="neutral">{student.committee_position}</Badge>
                ) : null}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </>
  );
}

// Phase 9 Step 2 — current students from /api/v1/public/students.
export default function Page() {
  const { t } = useLanguage();
  return (
    <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-10 md:px-6">
      <h1 className="mb-6 text-3xl font-bold text-navy">
        {t.pages.students.title}
      </h1>
      <StudentDirectory status="current" />
    </main>
  );
}
