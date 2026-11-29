"use client";

import { useState } from "react";
import Link from "next/link";
import { Menu, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useLanguage } from "@/lib/i18n/language-context";
import { Logo } from "./Logo";
import { LanguageSwitcher } from "./LanguageSwitcher";

const navItems = [
  { href: "/", key: "home" },
  { href: "/about", key: "about" },
  { href: "/students", key: "students" },
  { href: "/committees", key: "committee" },
  { href: "/events", key: "events" },
  { href: "/notices", key: "notices" },
  { href: "/news", key: "news" },
  { href: "/gallery", key: "gallery" },
  { href: "/membership", key: "membership" },
  { href: "/contact", key: "contact" },
] as const;

export function Header() {
  const { t } = useLanguage();
  const [open, setOpen] = useState(false);

  return (
    <header className="sticky top-0 z-50 border-b border-line bg-white">
      <div className="mx-auto flex h-[60px] w-full max-w-7xl items-center justify-between gap-2 px-3 md:h-[72px] md:gap-3 md:px-6">
        <Logo />

        <nav className="hidden items-center gap-1 xl:flex" aria-label="Main">
          {navItems.map((item) => (
            <Link
              key={item.key}
              href={item.href}
              className="whitespace-nowrap rounded-md px-2 py-2 text-sm font-medium text-ink transition-colors hover:bg-navy-light hover:text-navy"
            >
              {t.nav[item.key]}
            </Link>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          <LanguageSwitcher />
          <Link href="/login" className="hidden sm:block">
            <Button variant="outline" size="sm">
              {t.login}
            </Button>
          </Link>
          <Link href="/membership/apply" className="hidden sm:block">
            <Button size="sm">{t.apply}</Button>
          </Link>
          <Button
            variant="ghost"
            size="sm"
            className="h-11 w-11 px-0 xl:hidden"
            aria-expanded={open}
            aria-label={open ? t.closeMenu : t.menu}
            onClick={() => setOpen((prev) => !prev)}
          >
            {open ? <X className="h-6 w-6" /> : <Menu className="h-6 w-6" />}
          </Button>
        </div>
      </div>

      {open && (
        <nav
          className="border-t border-line bg-white px-4 py-3 xl:hidden"
          aria-label="Mobile"
        >
          <Link href="/membership/apply" onClick={() => setOpen(false)}>
            <Button className="mb-2 w-full">{t.apply}</Button>
          </Link>
          <ul className="flex flex-col">
            {navItems.map((item) => (
              <li key={item.key}>
                <Link
                  href={item.href}
                  onClick={() => setOpen(false)}
                  className="block rounded-md px-2 py-2.5 text-base font-medium text-ink hover:bg-navy-light hover:text-navy"
                >
                  {t.nav[item.key]}
                </Link>
              </li>
            ))}
            <li>
              <Link
                href="/login"
                onClick={() => setOpen(false)}
                className="block rounded-md px-2 py-2.5 text-base font-medium text-ink hover:bg-navy-light hover:text-navy"
              >
                {t.login}
              </Link>
            </li>
          </ul>
        </nav>
      )}
    </header>
  );
}
