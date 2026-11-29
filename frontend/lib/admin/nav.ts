/**Admin sidebar navigation (Phase 15 Step 1).

Each item names the permission that unlocks it — the sidebar
only shows items the logged-in user may use, and the backend
still enforces the same permission on every endpoint. ``enabled``
marks the pages that exist so far; later steps enable their
items as the pages land.
*/

export interface AdminNavItem {
  href: string;
  labelKey:
    | "overview"
    | "students"
    | "memberships"
    | "committees"
    | "events"
    | "notices"
    | "news"
    | "gallery"
    | "users"
    | "auditLogs";
  /** Permission that unlocks the item (null = any staff user). */
  permission: string | null;
  enabled: boolean;
}

export const ADMIN_NAV_ITEMS: AdminNavItem[] = [
  { href: "/admin", labelKey: "overview", permission: null, enabled: true },
  {
    href: "/admin/students",
    labelKey: "students",
    permission: "students.view",
    enabled: false,
  },
  {
    href: "/admin/memberships",
    labelKey: "memberships",
    permission: "memberships.view",
    enabled: false,
  },
  {
    href: "/admin/committees",
    labelKey: "committees",
    permission: "committees.view",
    enabled: false,
  },
  {
    href: "/admin/events",
    labelKey: "events",
    permission: "events.view",
    enabled: false,
  },
  {
    href: "/admin/notices",
    labelKey: "notices",
    permission: "notices.view",
    enabled: false,
  },
  {
    href: "/admin/news",
    labelKey: "news",
    permission: "news.view",
    enabled: false,
  },
  {
    href: "/admin/gallery",
    labelKey: "gallery",
    permission: "gallery.view",
    enabled: false,
  },
  {
    href: "/admin/users",
    labelKey: "users",
    permission: "users.manage",
    enabled: false,
  },
  {
    href: "/admin/audit-logs",
    labelKey: "auditLogs",
    permission: "admin.reports",
    enabled: false,
  },
];

export function visibleNavItems(
  permissions: string[],
): AdminNavItem[] {
  return ADMIN_NAV_ITEMS.filter(
    (item) =>
      item.enabled &&
      (item.permission === null || permissions.includes(item.permission)),
  );
}
