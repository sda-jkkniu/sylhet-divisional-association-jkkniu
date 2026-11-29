"use client";

import { useLanguage } from "@/lib/i18n/language-context";
import { listCommittees } from "@/lib/api/public";
import { useApi } from "@/lib/api/use-api";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/states";
import { CommitteeCard } from "../committee/page";

// Phase 9 Step 2 — all committees from /api/v1/public/committees.
export default function Page() {
  const { t } = useLanguage();
  const { data, failed, retry } = useApi(() => listCommittees(20, 0));

  return (
    <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-10 md:px-6">
      <h1 className="mb-6 text-3xl font-bold text-navy">
        {t.pages.committees.title}
      </h1>
      {data === null && !failed ? (
        <LoadingState />
      ) : failed ? (
        <ErrorState onRetry={retry} />
      ) : data !== null && data.items.length === 0 ? (
        <EmptyState message={t.common.empty} />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {data?.items.map((committee) => (
            <CommitteeCard key={committee.id} committee={committee} />
          ))}
        </div>
      )}
    </main>
  );
}
