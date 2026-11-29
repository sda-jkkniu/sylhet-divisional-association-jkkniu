"use client";

import Link from "next/link";
import { useLanguage } from "@/lib/i18n/language-context";
import { getHome } from "@/lib/api/public";
import { useApi } from "@/lib/api/use-api";
import { LoadingState } from "@/components/common/states";
import { Button } from "@/components/ui/button";

// Phase 16 Step 2 — real About page: the association's identity
// (verified wording) plus live counts from /api/v1/public/home.
// No invented history or mission text — that wording is still
// open (OD-10) and arrives from the Founder, not from this page.

export default function Page() {
  const { t } = useLanguage();
  const { data } = useApi(() => getHome());

  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-10 md:px-6">
      <h1 className="text-3xl font-bold text-navy">
        {t.infoPages.aboutTitle}
      </h1>
      <p className="mt-3 text-lg font-semibold text-green">
        {t.infoPages.aboutIntro}
      </p>
      <p className="mt-4 whitespace-pre-line text-base leading-relaxed text-ink">
        {t.infoPages.aboutBody}
      </p>

      {data ? (
        <dl className="mt-8 grid grid-cols-2 gap-4 md:grid-cols-4">
          <div className="rounded-lg border border-navy/15 bg-white p-4 text-center shadow-sm">
            <dt className="text-sm text-ink">{t.pages.students.title}</dt>
            <dd className="mt-1 text-2xl font-bold text-navy">
              {data.stats.students}
            </dd>
          </div>
          <div className="rounded-lg border border-navy/15 bg-white p-4 text-center shadow-sm">
            <dt className="text-sm text-ink">{t.pages.membership.title}</dt>
            <dd className="mt-1 text-2xl font-bold text-navy">
              {data.stats.members}
            </dd>
          </div>
          <div className="rounded-lg border border-navy/15 bg-white p-4 text-center shadow-sm">
            <dt className="text-sm text-ink">{t.pages.events.title}</dt>
            <dd className="mt-1 text-2xl font-bold text-navy">
              {data.stats.events}
            </dd>
          </div>
          <div className="rounded-lg border border-navy/15 bg-white p-4 text-center shadow-sm">
            <dt className="text-sm text-ink">{t.pages.committees.title}</dt>
            <dd className="mt-1 text-2xl font-bold text-navy">
              {data.stats.committees}
            </dd>
          </div>
        </dl>
      ) : (
        <LoadingState />
      )}

      <div className="mt-8 flex flex-wrap gap-3">
        <Link href="/committee">
          <Button variant="outline">{t.pages.committee.title}</Button>
        </Link>
        <Link href="/membership">
          <Button>{t.pages.membership.title}</Button>
        </Link>
      </div>
    </main>
  );
}
