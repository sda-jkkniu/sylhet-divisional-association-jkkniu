"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useLanguage } from "@/lib/i18n/language-context";
import { Logo } from "./Logo";

export function Footer() {
  const { t } = useLanguage();
  // The year is read on the client after mount, so prerendering never
  // evaluates new Date() and the server/client output stays identical.
  const [year, setYear] = useState(2026);

  useEffect(() => {
    const id = requestAnimationFrame(() =>
      setYear(new Date().getFullYear()),
    );
    return () => cancelAnimationFrame(id);
  }, []);

  const quickLinks = [
    { href: "/about", label: t.nav.about },
    { href: "/committees", label: t.nav.committee },
    { href: "/events", label: t.nav.events },
    { href: "/notices", label: t.nav.notices },
    { href: "/news", label: t.nav.news },
  ];

  const memberLinks = [
    { href: "/membership", label: t.nav.membership },
    { href: "/membership/apply", label: t.apply },
    { href: "/membership/status", label: t.nav.status },
    { href: "/login", label: t.login },
    { href: "/contact", label: t.nav.contact },
  ];

  return (
    <footer className="bg-navy-dark text-white">
      <div className="mx-auto grid w-full max-w-7xl grid-cols-1 gap-8 px-4 py-10 sm:grid-cols-2 md:px-6 lg:grid-cols-4">
        <div className="flex flex-col gap-3">
          <Logo variant="light" />
          <p className="text-sm leading-relaxed text-white/80">
            {t.footerAboutText}
          </p>
        </div>

        <nav aria-label="Quick links">
          <h3 className="mb-3 text-sm font-bold tracking-wide">
            {t.footerLinksTitle}
          </h3>
          <ul className="flex flex-col gap-2">
            {quickLinks.map((link) => (
              <li key={link.href}>
                <Link
                  href={link.href}
                  className="text-sm text-white/80 hover:text-white"
                >
                  {link.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <nav aria-label="Membership">
          <h3 className="mb-3 text-sm font-bold tracking-wide">
            {t.nav.membership}
          </h3>
          <ul className="flex flex-col gap-2">
            {memberLinks.map((link) => (
              <li key={link.href}>
                <Link
                  href={link.href}
                  className="text-sm text-white/80 hover:text-white"
                >
                  {link.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <div>
          <h3 className="mb-3 text-sm font-bold tracking-wide">
            {t.footerContactTitle}
          </h3>
          <p className="text-sm leading-relaxed text-white/80">
            {t.footerContactAddress}
          </p>
        </div>
      </div>

      <div className="border-t border-white/15">
        <p className="mx-auto w-full max-w-7xl px-4 py-4 text-center text-xs text-white/70 md:px-6">
          © {year} {t.footerAboutTitle} — {t.footerRights}
        </p>
      </div>
    </footer>
  );
}
