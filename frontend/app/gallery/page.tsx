"use client";

import Link from "next/link";
import { ImageIcon } from "lucide-react";
import { useLanguage } from "@/lib/i18n/language-context";
import { listAlbums } from "@/lib/api/public";
import { useApi } from "@/lib/api/use-api";
import {
  EmptyState,
  ErrorState,
  LoadingState,
} from "@/components/common/states";
import { Card } from "@/components/ui/card";

// Phase 9 Step 2 — real albums from /api/v1/public/gallery/albums.
export default function Page() {
  const { language, t } = useLanguage();
  const { data, failed, retry } = useApi(() => listAlbums(20, 0));

  return (
    <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-10 md:px-6">
      <h1 className="mb-6 text-3xl font-bold text-navy">
        {t.pages.gallery.title}
      </h1>
      {data === null && !failed ? (
        <LoadingState />
      ) : failed ? (
        <ErrorState onRetry={retry} />
      ) : data !== null && data.items.length === 0 ? (
        <EmptyState message={t.common.empty} />
      ) : (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {data?.items.map((album) => (
            <Link key={album.id} href={`/gallery/${album.id}`}>
              <Card className="overflow-hidden transition-shadow hover:shadow-md">
                <div className="flex aspect-[4/3] flex-col items-center justify-center gap-2 bg-navy-light text-muted">
                  <ImageIcon className="h-8 w-8" />
                  <span className="px-2 text-center text-sm font-medium">
                    {language === "bn" && album.title_bn
                      ? album.title_bn
                      : album.title}
                  </span>
                  <span className="text-xs">
                    {album.media_count}{" "}
                    {language === "bn" ? "টি মিডিয়া" : "items"}
                  </span>
                </div>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </main>
  );
}
