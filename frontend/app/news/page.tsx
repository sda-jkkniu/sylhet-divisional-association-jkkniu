"use client";

import Link from "next/link";
import { useLanguage } from "@/lib/i18n/language-context";
import { listNews } from "@/lib/api/public";
import { useApi } from "@/lib/api/use-api";
import { formatDate, isRecent } from "@/lib/utils/format";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/states";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

// Phase 9 Step 2 — real news from /api/v1/public/news.
export default function Page() {
  const { language, t } = useLanguage();
  const { data, failed, retry } = useApi(() => listNews(20, 0));

  return (
    <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-10 md:px-6">
      <h1 className="mb-6 text-3xl font-bold text-navy">
        {t.pages.news.title}
      </h1>
      {data === null && !failed ? (
        <LoadingState />
      ) : failed ? (
        <ErrorState onRetry={retry} />
      ) : data !== null && data.items.length === 0 ? (
        <EmptyState message={t.common.empty} />
      ) : (
        <div className="grid gap-4 md:grid-cols-3">
          {data?.items.map((article) => (
            <Link key={article.id} href={`/news/${article.id}`}>
              <Card className="h-full transition-shadow hover:shadow-md">
                <CardHeader>
                  <div className="flex items-start justify-between gap-2">
                    <CardTitle className="text-base leading-snug">
                      {language === "bn" && article.title_bn
                        ? article.title_bn
                        : article.title}
                    </CardTitle>
                    {isRecent(article.published_at) ? (
                      <Badge variant="active">{t.home.newBadge}</Badge>
                    ) : null}
                  </div>
                  <CardDescription>
                    {formatDate(article.published_at, language)}
                  </CardDescription>
                </CardHeader>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </main>
  );
}
