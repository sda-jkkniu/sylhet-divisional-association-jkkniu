"use client";

import { useLanguage } from "@/lib/i18n/language-context";
import type { PageKey } from "@/lib/i18n/dictionary";
import { Badge } from "@/components/ui/badge";

// Shared placeholder for Phase 5 D6 route pages.
// Real content for each page arrives in Phase 9 and later phases.
export function PagePlaceholder({
  pageKey,
  extra,
}: {
  pageKey: PageKey;
  extra?: string;
}) {
  const { t } = useLanguage();
  const page = t.pages[pageKey];

  return (
    <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col items-center justify-center gap-4 px-4 py-16 text-center md:px-6">
      <Badge variant="neutral">{t.home.comingSoon}</Badge>
      <h1 className="text-3xl font-bold text-navy sm:text-4xl">{page.title}</h1>
      <p className="max-w-xl text-base leading-relaxed text-muted">
        {page.description}
      </p>
      {extra ? (
        <p className="rounded-md bg-navy-light px-3 py-1 text-sm font-medium text-navy">
          {extra}
        </p>
      ) : null}
    </main>
  );
}
