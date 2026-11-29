"use client";

import { Suspense } from "react";

import { useParams } from "next/navigation";
import Link from "next/link";
import { useLanguage } from "@/lib/i18n/language-context";
import { getNotice } from "@/lib/api/public";
import { useApi } from "@/lib/api/use-api";
import { formatDate } from "@/lib/utils/format";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/states";
import { Button } from "@/components/ui/button";

// Phase 9 Step 2 — real notice detail from /api/v1/public/notices/{id}.
function DetailContent() {
  const params = useParams<{ id: string }>();
  const { language, t } = useLanguage();
  const { data, failed, retry } = useApi(() => getNotice(params.id), params.id);

  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-10 md:px-6">
      <Link href="/notices">
        <Button variant="ghost" size="sm">
          ← {t.pages.notices.title}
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
          <p className="mt-2 text-sm text-muted">
            {formatDate(data.published_at, language)}
          </p>
          <p className="mt-6 whitespace-pre-line text-base leading-relaxed text-ink">
            {language === "bn" && data.body_bn ? data.body_bn : data.body}
          </p>
          {data.pdf_url ? (
            <a
              href={data.pdf_url}
              target="_blank"
              rel="noreferrer"
              className="mt-6 inline-block"
            >
              <Button>PDF</Button>
            </a>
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
