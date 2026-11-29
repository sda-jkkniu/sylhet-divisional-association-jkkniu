"use client";

import { useLanguage } from "@/lib/i18n/language-context";

// Phase 16 Step 2 — real History page. The final wording is
// still open (OD-10): this page says so honestly instead of
// inventing the association's history.

export default function Page() {
  const { t } = useLanguage();

  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-10 md:px-6">
      <h1 className="text-3xl font-bold text-navy">
        {t.infoPages.historyTitle}
      </h1>
      <p className="mt-4 whitespace-pre-line text-base leading-relaxed text-ink">
        {t.infoPages.historyNote}
      </p>
    </main>
  );
}
