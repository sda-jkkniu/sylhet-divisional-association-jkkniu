"use client";

import { Suspense } from "react";

import { useParams } from "next/navigation";
import Link from "next/link";
import { ImageIcon, Play } from "lucide-react";
import { useLanguage } from "@/lib/i18n/language-context";
import { getAlbum } from "@/lib/api/public";
import { useApi } from "@/lib/api/use-api";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/states";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

// Phase 9 Step 2 — real album detail from /api/v1/public/gallery/albums/{id}.
function DetailContent() {
  const params = useParams<{ id: string }>();
  const { language, t } = useLanguage();
  const { data, failed, retry } = useApi(() => getAlbum(params.id), params.id);

  return (
    <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-10 md:px-6">
      <Link href="/gallery">
        <Button variant="ghost" size="sm">
          ← {t.pages.gallery.title}
        </Button>
      </Link>
      {data === null && !failed ? (
        <LoadingState />
      ) : failed ? (
        <ErrorState onRetry={retry} />
      ) : data === null ? (
        <EmptyState message={t.common.empty} />
      ) : (
        <>
          <h1 className="mt-4 text-3xl font-bold text-navy">
            {language === "bn" && data.title_bn ? data.title_bn : data.title}
          </h1>
          {data.description ? (
            <p className="mt-2 max-w-2xl text-base text-muted">
              {data.description}
            </p>
          ) : null}
          {data.media === undefined || data.media.length === 0 ? (
            <EmptyState message={t.common.empty} />
          ) : (
            <div className="mt-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
              {data.media.map((item) => (
                <Card key={item.id} className="overflow-hidden">
                  <div className="flex aspect-[4/3] flex-col items-center justify-center gap-2 bg-navy-light text-muted">
                    {item.media_type === "video" ? (
                      <Play className="h-8 w-8" />
                    ) : (
                      <ImageIcon className="h-8 w-8" />
                    )}
                    <span className="px-2 text-center text-sm font-medium">
                      {item.caption ?? ""}
                    </span>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </>
      )}
    </main>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<LoadingState />}>
      <DetailContent />
    </Suspense>
  );
}
