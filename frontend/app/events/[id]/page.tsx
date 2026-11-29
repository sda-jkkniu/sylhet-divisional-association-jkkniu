"use client";

import { Suspense } from "react";

import { useParams } from "next/navigation";
import Link from "next/link";
import { CalendarDays } from "lucide-react";
import { useLanguage } from "@/lib/i18n/language-context";
import { getEvent } from "@/lib/api/public";
import { useApi } from "@/lib/api/use-api";
import { formatDate } from "@/lib/utils/format";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/states";
import { Button } from "@/components/ui/button";

// Phase 9 Step 2 — real event detail from /api/v1/public/events/{id}.
function DetailContent() {
  const params = useParams<{ id: string }>();
  const { language, t } = useLanguage();
  const { data, failed, retry } = useApi(() => getEvent(params.id), params.id);

  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-10 md:px-6">
      <Link href="/events">
        <Button variant="ghost" size="sm">
          ← {t.pages.events.title}
        </Button>
      </Link>
      {data === null && !failed ? (
        <LoadingState />
      ) : failed ? (
        <ErrorState onRetry={retry} />
      ) : data === null ? (
        <EmptyState message={t.common.empty} />
      ) : (
        <>
          <h1 className="mt-4 text-3xl font-bold leading-snug text-navy">
            {language === "bn" && data.title_bn ? data.title_bn : data.title}
          </h1>
          <p className="mt-2 flex items-center gap-2 text-sm font-semibold text-green">
            <CalendarDays className="h-4 w-4" />
            {formatDate(data.event_date, language)}
            {data.location ? ` · ${data.location}` : ""}
          </p>
          {data.description ? (
            <p className="mt-6 whitespace-pre-line text-base leading-relaxed text-ink">
              {data.description}
            </p>
          ) : null}
        </>
      )}
    </main>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<LoadingState />}>
      <DetailContent />
    </Suspense>
  );
}
