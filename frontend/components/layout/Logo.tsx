import Link from "next/link";
import { useLanguage } from "@/lib/i18n/language-context";

// Phase 3 Design System — Text Logo: 48x48px Navy square with white "SDA",
// two-line name on the right.
export function Logo() {
  const { t } = useLanguage();

  return (
    <Link href="/" className="flex shrink-0 items-center gap-3" aria-label={t.orgName}>
      <span className="flex h-12 w-12 items-center justify-center rounded-md bg-navy text-lg font-bold tracking-wide text-white">
        SDA
      </span>
      <span className="flex flex-col leading-tight">
        <span className="text-sm font-bold text-navy sm:text-base">
          {t.orgName}
        </span>
        <span className="text-xs font-semibold tracking-widest text-muted">
          {t.orgShort}
        </span>
      </span>
    </Link>
  );
}
