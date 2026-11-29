import Link from "next/link";
import { useLanguage } from "@/lib/i18n/language-context";

// Phase 3 Design System — Text Logo: 48x48px Navy square with white "SDA",
// two-line name on the right. variant="light" renders the name in white
// for use on the dark Navy footer.
export function Logo({ variant = "dark" }: { variant?: "dark" | "light" }) {
  const { language, t } = useLanguage();
  const nameColor = variant === "light" ? "text-white" : "text-navy";
  const shortColor =
    variant === "light" ? "text-white/70" : "text-muted";
  // English name is longer than the Bengali one: let it wrap to two lines
  // on small screens instead of being cut off; Bengali stays on one line.
  const nameWrap =
    language === "en" ? "text-[11px] sm:text-base" : "whitespace-nowrap text-xs sm:text-base";

  return (
    <Link href="/" className="flex min-w-0 shrink items-center gap-2 sm:shrink-0 sm:gap-3" aria-label={t.orgName}>
      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-navy text-base font-bold tracking-wide text-white sm:h-12 sm:w-12 sm:text-lg">
        SDA
      </span>
      <span className="flex min-w-0 flex-col leading-tight">
        <span className={`font-bold ${nameColor} ${nameWrap}`}>
          {t.orgName}
        </span>
        <span className={`text-[11px] font-semibold tracking-widest sm:text-xs ${shortColor}`}>
          {t.orgShort}
        </span>
      </span>
    </Link>
  );
}
