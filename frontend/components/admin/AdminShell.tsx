/**Admin dashboard shell (Phase 15 Step 1).

Navy sidebar (desktop) that becomes a hamburger drawer on
mobile (360px+), a top bar with the language switcher and the
logged-in user's name + logout, and role-based navigation:
only menu items the user's permissions unlock are shown.
Visitors who are not logged in are sent to /login; a pure
Member (whose pages live under /account) sees a staff-only
note instead of the dashboard.
*/

"use client";

import { Suspense, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth/auth-context";
import { useLanguage } from "@/lib/i18n/language-context";
import { MEMBER_NAV_ITEMS, visibleNavItems } from "@/lib/admin/nav";
import { Logo } from "@/components/layout/Logo";
import { LanguageSwitcher } from "@/components/layout/LanguageSwitcher";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/common/states";

export function AdminShell({ children }: { children: ReactNode }) {
  // usePathname cannot run during static prerendering (Next.js 16
  // rule), so the pathname-dependent shell streams behind Suspense.
  return (
    <Suspense fallback={null}>
      <AdminShellContent>{children}</AdminShellContent>
    </Suspense>
  );
}

function AdminShellContent({ children }: { children: ReactNode }) {
  const { t } = useLanguage();
  const { user, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [menuOpen, setMenuOpen] = useState(false);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <LoadingState />
      </div>
    );
  }
  if (user === null) {
    router.replace("/login");
    return (
      <div className="flex min-h-screen items-center justify-center">
        <LoadingState />
      </div>
    );
  }
  const isMemberOnly =
    user.roles.length > 0 && user.roles.every((role) => role === "member");

  // Phase 15 Step 2 — a Member gets their own menu (profile,
  // my events, change password) instead of the staff menu.
  const items = isMemberOnly
    ? MEMBER_NAV_ITEMS.map((item) => ({
        href: item.href,
        label: t.admin[item.labelKey],
      }))
    : visibleNavItems(user.permissions).map((item) => ({
        href: item.href,
        label: t.admin[item.labelKey],
      }));
  const nav = (
    <nav aria-label={t.admin.dashboard} className="flex flex-col gap-1 p-3">
      {items.map((item) => {
        const active =
          item.href === "/admin"
            ? pathname === "/admin"
            : pathname === item.href ||
              pathname.startsWith(`${item.href}/`);
        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={() => setMenuOpen(false)}
            className={`rounded-lg px-3 py-2.5 text-sm font-medium ${
              active
                ? "bg-white/15 text-white"
                : "text-white/80 hover:bg-white/10 hover:text-white"
            }`}
          >
            {item.label}
          </Link>
        );
      })}
    </nav>
  );

  async function handleLogout() {
    await logout();
    router.replace("/login");
  }

  return (
    <div className="flex min-h-screen bg-page">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 left-0 hidden w-64 flex-col bg-navy md:flex">
        <div className="border-b border-white/10 px-4 py-4">
          <Logo variant="light" />
        </div>
        <div className="flex-1 overflow-y-auto">{nav}</div>
        <div className="border-t border-white/10 p-3">
          <Link
            href="/"
            className="block rounded-lg px-3 py-2 text-sm text-white/80 hover:bg-white/10 hover:text-white"
          >
            {t.admin.backToSite}
          </Link>
        </div>
      </aside>

      {/* Mobile drawer */}
      {menuOpen ? (
        <div className="fixed inset-0 z-50 md:hidden">
          <button
            aria-label={t.closeMenu}
            onClick={() => setMenuOpen(false)}
            className="absolute inset-0 bg-black/50"
          />
          <aside className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col bg-navy">
            <div className="flex items-center justify-between border-b border-white/10 px-4 py-4">
              <Logo variant="light" />
              <button
                aria-label={t.closeMenu}
                onClick={() => setMenuOpen(false)}
                className="rounded-lg px-3 py-2 text-sm text-white/80 hover:bg-white/10"
              >
                ✕
              </button>
            </div>
            <div className="flex-1 overflow-y-auto">{nav}</div>
          </aside>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col md:ml-64">
        <header className="sticky top-0 z-40 flex h-16 items-center gap-3 border-b border-border bg-white px-3 md:px-6">
          <button
            aria-label={t.admin.openMenu}
            onClick={() => setMenuOpen(true)}
            className="rounded-lg border border-border px-3 py-2 text-sm font-medium md:hidden"
          >
            ☰
          </button>
          <h1 className="min-w-0 flex-1 truncate text-lg font-semibold">
            {t.admin.dashboard}
          </h1>
          <LanguageSwitcher />
          <span className="hidden max-w-40 truncate text-sm font-medium sm:block">
            {user.full_name}
          </span>
          <Button variant="outline" onClick={handleLogout}>
            {t.auth.logout}
          </Button>
        </header>
        <main className="mx-auto w-full max-w-5xl flex-1 px-3 py-6 md:px-6">
          {children}
        </main>
      </div>
    </div>
  );
}
