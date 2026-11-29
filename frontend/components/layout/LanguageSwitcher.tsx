"use client";

import { cn } from "@/lib/utils";
import { useLanguage } from "@/lib/i18n/language-context";
import type { Language } from "@/lib/i18n/dictionary";
import { Button } from "@/components/ui/button";

const options: { code: Language; label: string }[] = [
  { code: "bn", label: "বাংলা" },
  { code: "en", label: "EN" },
];

export function LanguageSwitcher() {
  const { language, setLanguage } = useLanguage();

  return (
    <div
      className="flex items-center rounded-md border border-line bg-white p-0.5"
      role="group"
      aria-label="Language / ভাষা"
    >
      {options.map((option) => (
        <Button
          key={option.code}
          variant="ghost"
          size="sm"
          aria-pressed={language === option.code}
          onClick={() => setLanguage(option.code)}
          className={cn(
            "h-8 px-2.5 text-xs font-semibold",
            language === option.code
              ? "bg-navy text-white hover:bg-navy hover:text-white"
              : "text-muted hover:text-navy",
          )}
        >
          {option.label}
        </Button>
      ))}
    </div>
  );
}
