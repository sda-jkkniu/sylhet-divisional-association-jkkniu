/**Bulk student import wizard (Phase 15 Step 2).

1. Download the CSV / Excel template.
2. Upload a file — the preview endpoint validates every row.
3. The preview table marks each row valid / invalid with its
   errors; the import button then inserts only the valid rows.
*/

"use client";

import { useState } from "react";
import Link from "next/link";
import { useLanguage } from "@/lib/i18n/language-context";
import { ApiError } from "@/lib/api/client";
import {
  downloadImportTemplate,
  importStudents,
  previewImport,
  type ImportPreview,
  type ImportResult,
} from "@/lib/api/students";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/common/states";

export default function AdminStudentImportPage() {
  const { t } = useLanguage();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function handlePreview(selected: File) {
    setFile(selected);
    setPreview(null);
    setResult(null);
    setError("");
    setBusy(true);
    try {
      setPreview(await previewImport(selected));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  async function handleImport() {
    if (file === null) return;
    setError("");
    setBusy(true);
    try {
      setResult(await importStudents(file));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="flex-1 text-2xl font-bold">{t.admin.importTitle}</h2>
        <Link href="/admin/students">
          <Button variant="outline">{t.admin.backToStudents}</Button>
        </Link>
      </div>
      <p className="text-sm text-muted">{t.admin.importDescription}</p>

      {error ? (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
          {error}
        </p>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>1 · {t.admin.downloadTemplateCsv}</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            onClick={() => downloadImportTemplate("csv")}
          >
            {t.admin.downloadTemplateCsv}
          </Button>
          <Button
            variant="outline"
            onClick={() => downloadImportTemplate("xlsx")}
          >
            {t.admin.downloadTemplateXlsx}
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>2 · {t.admin.chooseFile}</CardTitle>
        </CardHeader>
        <CardContent>
          <input
            type="file"
            accept=".csv,.xlsx"
            onChange={(e) => {
              const selected = e.target.files?.[0];
              if (selected) void handlePreview(selected);
            }}
            className="w-full text-sm"
          />
          {busy && preview === null ? (
            <p className="mt-3 text-sm text-muted">{t.common.loading}</p>
          ) : null}
        </CardContent>
      </Card>

      {preview !== null ? (
        <Card>
          <CardHeader>
            <CardTitle>
              3 · {t.admin.preview} — {preview.valid_rows}{" "}
              {t.admin.validRows} · {preview.invalid_rows} {t.admin.invalidRows}
            </CardTitle>
          </CardHeader>
          <CardContent className="px-0 py-0">
            {preview.rows.length === 0 ? (
              <div className="px-4 py-4">
                <EmptyState message={t.common.empty} />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[560px] text-left text-sm">
                  <thead>
                    <tr className="border-b border-line text-muted">
                      <th className="px-4 py-3 font-medium">#</th>
                      <th className="px-4 py-3 font-medium">{t.admin.fullName}</th>
                      <th className="px-4 py-3 font-medium">{t.admin.studentId}</th>
                      <th className="px-4 py-3 font-medium">{t.admin.rowErrors}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {preview.rows.map((row) => (
                      <tr
                        key={row.row_number}
                        className={`border-b border-line last:border-0 ${
                          row.valid ? "" : "bg-red-50"
                        }`}
                      >
                        <td className="px-4 py-3">{row.row_number}</td>
                        <td className="px-4 py-3">
                          {row.data.full_name || "—"}
                        </td>
                        <td className="px-4 py-3">
                          {row.data.university_student_id || "—"}
                        </td>
                        <td className="px-4 py-3">
                          {row.valid ? "✓" : row.errors.join("; ")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      ) : null}

      {preview !== null && preview.valid_rows > 0 && result === null ? (
        <div>
          <Button disabled={busy} onClick={() => void handleImport()}>
            {busy ? t.admin.importing : t.admin.importButton}
          </Button>
        </div>
      ) : null}

      {result !== null ? (
        <Card>
          <CardHeader>
            <CardTitle>{t.admin.importDone}</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-2 text-sm">
            <p>
              {t.admin.inserted}: <strong>{result.inserted}</strong> ·{" "}
              {t.admin.skipped}: <strong>{result.skipped}</strong> ·{" "}
              {t.admin.preview}: <strong>{result.total_rows}</strong>
            </p>
            {result.errors.length > 0 ? (
              <ul className="flex flex-col gap-1">
                {result.errors.map((e) => (
                  <li key={e.row_number} className="text-error">
                    #{e.row_number}: {e.errors.join("; ")}
                  </li>
                ))}
              </ul>
            ) : null}
            <div>
              <Link href="/admin/students">
                <Button variant="outline">{t.admin.backToStudents}</Button>
              </Link>
            </div>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
