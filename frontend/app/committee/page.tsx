"use client";

import { useLanguage } from "@/lib/i18n/language-context";
import { listCommittees, type Committee } from "@/lib/api/public";
import { useApi } from "@/lib/api/use-api";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/states";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

// Shared committee card — positions with their consenting members.
export function CommitteeCard({ committee }: { committee: Committee }) {
  const { language } = useLanguage();
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-xl leading-snug">
          {language === "bn" && committee.name_bn
            ? committee.name_bn
            : committee.name}
        </CardTitle>
        <p className="text-sm text-muted">
          {committee.term_start} – {committee.term_end}
        </p>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {committee.positions.map((position) => (
          <div key={position.id}>
            <p className="text-sm font-semibold text-navy">
              {language === "bn" && position.title_bn
                ? position.title_bn
                : position.title}
            </p>
            {position.members.length === 0 ? (
              <p className="mt-1 text-sm text-muted">—</p>
            ) : (
              <ul className="mt-1 flex flex-col gap-1">
                {position.members.map((member) => (
                  <li key={member.full_name} className="text-sm text-ink">
                    {member.full_name}
                    <span className="text-muted">
                      {" "}
                      · {member.department} · {member.session}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

// Phase 9 Step 2 — current committee from /api/v1/public/committees.
export default function Page() {
  const { t } = useLanguage();
  const { data, failed, retry } = useApi(() => listCommittees(20, 0));

  const current =
    data?.items.find((committee) => committee.is_current) ?? null;

  return (
    <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-10 md:px-6">
      <div className="mb-6 flex items-center gap-3">
        <h1 className="text-3xl font-bold text-navy">
          {t.pages.committee.title}
        </h1>
        {current ? <Badge variant="active">{t.home.newBadge}</Badge> : null}
      </div>
      {data === null && !failed ? (
        <LoadingState />
      ) : failed ? (
        <ErrorState onRetry={retry} />
      ) : current === null ? (
        <EmptyState message={t.common.empty} />
      ) : (
        <div className="max-w-3xl">
          <CommitteeCard committee={current} />
        </div>
      )}
    </main>
  );
}
