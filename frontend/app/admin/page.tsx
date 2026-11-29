/**Admin overview page (Phase 15 Step 1).

Stat cards (students, pending applications, active members,
upcoming events, published content) and the most recent audit
activity, from GET /api/v1/admin/overview.
*/

"use client";

import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import { fetchOverview } from "@/lib/api/admin";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";

function StatCard({ label, value }: { label: string; value: number }) {
  return (
    <Card>
      <CardContent className="px-4 py-5">
        <p className="text-3xl font-bold text-navy">{value}</p>
        <p className="mt-1 text-sm text-muted">{label}</p>
      </CardContent>
    </Card>
  );
}

export default function AdminOverviewPage() {
  const { t } = useLanguage();
  const { data, failed, retry } = useApi(fetchOverview);

  if (failed) {
    return <ErrorState onRetry={retry} />;
  }
  if (data === null) {
    return <LoadingState />;
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h2 className="text-2xl font-bold">{t.admin.overview}</h2>
      </div>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <StatCard label={t.admin.totalStudents} value={data.students.total} />
        <StatCard
          label={t.admin.pendingApplications}
          value={data.memberships.pending}
        />
        <StatCard label={t.admin.activeMembers} value={data.memberships.active} />
        <StatCard label={t.admin.upcomingEvents} value={data.events.upcoming} />
        <StatCard
          label={t.admin.publishedNotices}
          value={data.content.notices_published}
        />
        <StatCard
          label={t.admin.publishedNews}
          value={data.content.news_published}
        />
      </div>
      <Card>
        <CardHeader>
          <CardTitle>{t.admin.recentActivity}</CardTitle>
        </CardHeader>
        <CardContent>
          {data.recent_activity.length === 0 ? (
            <EmptyState message={t.admin.noActivity} />
          ) : (
            <ul className="flex flex-col divide-y divide-border">
              {data.recent_activity.map((row) => (
                <li key={row.id} className="flex flex-col gap-0.5 py-3 first:pt-0 last:pb-0">
                  <span className="text-sm font-medium">{row.action}</span>
                  <span className="text-xs text-muted">
                    {[row.user, row.created_at].filter(Boolean).join(" · ")}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
