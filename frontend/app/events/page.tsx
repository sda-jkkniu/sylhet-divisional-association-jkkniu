"use client";

import Link from "next/link";
import { CalendarDays } from "lucide-react";
import { useLanguage } from "@/lib/i18n/language-context";
import { listEvents } from "@/lib/api/public";
import { useApi } from "@/lib/api/use-api";
import { formatDate } from "@/lib/utils/format";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/states";
import {
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

// Phase 9 Step 2 — real events from /api/v1/public/events.
export default function Page() {
  const { language, t } = useLanguage();
  const { data, failed, retry } = useApi(() => listEvents(20, 0));

  return (
    <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-10 md:px-6">
      <h1 className="mb-6 text-3xl font-bold text-navy">
        {t.pages.events.title}
      </h1>
      {data === null && !failed ? (
        <LoadingState />
      ) : failed ? (
        <ErrorState onRetry={retry} />
      ) : data !== null && data.items.length === 0 ? (
        <EmptyState message={t.common.empty} />
      ) : (
        <div className="grid gap-4 md:grid-cols-3">
          {data?.items.map((event) => (
            <Link key={event.id} href={`/events/${event.id}`}>
              <Card className="h-full transition-shadow hover:shadow-md">
                <CardHeader>
                  <div className="flex items-center gap-2 text-sm font-semibold text-green">
                    <CalendarDays className="h-4 w-4" />
                    {formatDate(event.event_date, language)}
                  </div>
                  <CardTitle className="text-base leading-snug">
                    {language === "bn" && event.title_bn
                      ? event.title_bn
                      : event.title}
                  </CardTitle>
                  <CardDescription>{event.location}</CardDescription>
                </CardHeader>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </main>
  );
}
