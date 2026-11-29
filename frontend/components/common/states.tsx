/**Shared loading / error / empty states for API pages (Phase 9 Step 2). */

"use client";

import { Button } from "@/components/ui/button";
import { useLanguage } from "@/lib/i18n/language-context";

export function LoadingState() {
  const { t } = useLanguage();
  return (
    <p className="py-16 text-center text-base text-muted" role="status">
      {t.common.loading}
    </p>
  );
}

export function ErrorState({ onRetry }: { onRetry: () => void }) {
  const { t } = useLanguage();
  return (
    <div className="flex flex-col items-center gap-4 py-16 text-center">
      <p className="max-w-md text-base leading-relaxed text-error">
        {t.common.loadError}
      </p>
      <Button variant="outline" onClick={onRetry}>
        {t.common.retry}
      </Button>
    </div>
  );
}

export function EmptyState({ message }: { message: string }) {
  return (
    <p className="py-16 text-center text-base text-muted">{message}</p>
  );
}
