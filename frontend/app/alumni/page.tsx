"use client";

import { useLanguage } from "@/lib/i18n/language-context";
import { StudentDirectory } from "../students/page";

// Phase 9 Step 2 — alumni from /api/v1/public/students?status=alumni.
export default function Page() {
  const { t } = useLanguage();
  return (
    <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-10 md:px-6">
      <h1 className="mb-6 text-3xl font-bold text-navy">
        {t.pages.alumni.title}
      </h1>
      <StudentDirectory status="alumni" />
    </main>
  );
}
