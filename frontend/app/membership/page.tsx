"use client";

import Link from "next/link";
import { useLanguage } from "@/lib/i18n/language-context";
import { Button } from "@/components/ui/button";

// Phase 16 Step 2 — real Membership info page: who can apply
// (SRS eligibility — current JKKNIU students from the four
// Sylhet Division districts), how the process works and the
// 1-year term, with links to the real Apply and Status pages.

export default function Page() {
  const { t } = useLanguage();

  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-10 md:px-6">
      <h1 className="text-3xl font-bold text-navy">
        {t.infoPages.membershipTitle}
      </h1>

      <h2 className="mt-8 text-xl font-bold text-navy">
        {t.infoPages.whoCanApply}
      </h2>
      <p className="mt-2 text-base leading-relaxed text-ink">
        {t.infoPages.whoCanApplyBody}
      </p>

      <h2 className="mt-8 text-xl font-bold text-navy">
        {t.infoPages.howItWorks}
      </h2>
      <ol className="mt-2 list-decimal space-y-2 pl-6 text-base leading-relaxed text-ink">
        <li>{t.infoPages.stepApply}</li>
        <li>{t.infoPages.stepReview}</li>
        <li>{t.infoPages.stepApprove}</li>
      </ol>
      <p className="mt-4 text-base leading-relaxed text-ink">
        {t.infoPages.termNote}
      </p>

      <div className="mt-8 flex flex-wrap gap-3">
        <Link href="/membership/apply">
          <Button>{t.infoPages.applyNow}</Button>
        </Link>
        <Link href="/membership/status">
          <Button variant="outline">{t.infoPages.checkStatus}</Button>
        </Link>
      </div>
    </main>
  );
}
