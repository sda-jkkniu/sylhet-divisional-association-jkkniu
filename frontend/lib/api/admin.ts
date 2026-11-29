/**Admin dashboard API calls (Phase 15 Step 1).

Overview stats from ``GET /api/v1/admin/overview``.
*/

import { apiFetch } from "./client";

export interface OverviewActivity {
  id: string;
  action: string;
  resource_type: string;
  user: string | null;
  created_at: string | null;
}

export interface AdminOverview {
  students: { total: number; current: number; alumni: number };
  memberships: { pending: number; active: number };
  events: { upcoming: number };
  content: {
    notices_published: number;
    news_published: number;
    albums_published: number;
  };
  recent_activity: OverviewActivity[];
}

export function fetchOverview(): Promise<AdminOverview> {
  return apiFetch<AdminOverview>("/api/v1/admin/overview");
}
