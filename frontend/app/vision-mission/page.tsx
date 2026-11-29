"use client";

import { useLanguage } from "@/lib/i18n/language-context";

// Phase 16 Step 2 — real Vision & Mission page. The final
// wording is still open (OD-10): this page says so honestly
// instead of inventing the association's vision and mission.

export default function Page() {
  const { t } = useLanguage();

  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-10 md:px-6">
      <h1 className="text-3xl font-bold text-navy">
        {t.infoPages.visionTitle}
      </h1>
      <p className="mt-4 whitespace-pre-line text-base leading-relaxed text-ink">
        {t.infoPages.visionNote}
      </p>
    </main>
  );
}
