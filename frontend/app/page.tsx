"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { CalendarDays, ImageIcon, Users } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { useLanguage } from "@/lib/i18n/language-context";
import { getHome, type HomeData } from "@/lib/api/public";
import { formatDate, isRecent } from "@/lib/utils/format";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";

// Phase 9 Step 2 — Homepage loads real data from /api/v1/public/home.
// The hero text stays in the dictionary; every section below it is live.
export default function Home() {
  const { language, t } = useLanguage();
  const home = t.home;
  const [data, setData] = useState<HomeData | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    getHome()
      .then((result) => {
        if (!cancelled) {
          setData(result);
          setFailed(false);
        }
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  return (
    <main className="flex flex-1 flex-col">
      {/* Hero */}
      <section className="bg-navy text-white">
        <div className="mx-auto flex w-full max-w-7xl flex-col items-center gap-6 px-4 py-16 text-center md:px-6 md:py-24">
          <h1 className="max-w-3xl text-3xl font-bold leading-snug sm:text-5xl">
            {home.heroTitle}
          </h1>
          <p className="max-w-2xl text-base leading-relaxed text-white/85 sm:text-lg">
            {home.heroSubtitle}
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3">
            <Link href="/membership/apply">
              <Button variant="accent" size="lg">
                {home.heroApply}
              </Button>
            </Link>
            <Link href="/notices">
              <Button
                variant="outline"
                size="lg"
                className="border-white/40 bg-transparent text-white hover:bg-white/10 hover:text-white"
              >
                {home.heroNotices}
              </Button>
            </Link>
          </div>
        </div>
      </section>

      {data === null && !failed ? (
        <LoadingState />
      ) : failed ? (
        <ErrorState
          onRetry={() => {
            setFailed(false);
            setData(null);
            setAttempt((n) => n + 1);
          }}
        />
      ) : data === null ? null : (
        <>
          {/* Quick Stats */}
          <section className="mx-auto w-full max-w-7xl px-4 py-10 md:px-6">
            <h2 className="mb-6 text-center text-2xl font-bold text-navy">
              {home.statsTitle}
            </h2>
            <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              {(
                [
                  ["students", data.stats.students],
                  ["members", data.stats.members],
                  ["events", data.stats.events],
                  ["committees", data.stats.committees],
                ] as const
              ).map(([key, value]) => (
                <Card key={key} className="text-center">
                  <CardContent className="pt-6">
                    <p className="text-3xl font-bold text-navy">{value}</p>
                    <p className="mt-1 text-sm text-muted">
                      {
                        home[
                          `stats${key[0].toUpperCase()}${key.slice(1)}` as keyof typeof home
                        ] as string
                      }
                    </p>
                  </CardContent>
                </Card>
              ))}
            </div>
          </section>

          {/* Latest Notices */}
          <section className="mx-auto w-full max-w-7xl px-4 pb-10 md:px-6">
            <div className="mb-6 flex items-center justify-between">
              <h2 className="text-2xl font-bold text-navy">
                {home.noticesTitle}
              </h2>
              <Link href="/notices">
                <Button variant="ghost" size="sm">
                  {home.noticesViewAll} →
                </Button>
              </Link>
            </div>
            {data.notices.length === 0 ? (
              <EmptyState message={t.common.empty} />
            ) : (
              <div className="grid gap-4 md:grid-cols-3">
                {data.notices.map((notice) => (
                  <Link key={notice.id} href={`/notices/${notice.id}`}>
                    <Card className="h-full transition-shadow hover:shadow-md">
                      <CardHeader>
                        <div className="flex items-start justify-between gap-2">
                          <CardTitle className="text-base leading-snug">
                            {language === "bn" && notice.title_bn
                              ? notice.title_bn
                              : notice.title}
                          </CardTitle>
                          {isRecent(notice.published_at) ? (
                            <Badge variant="active">{home.newBadge}</Badge>
                          ) : null}
                        </div>
                        <CardDescription>
                          {formatDate(notice.published_at, language)}
                        </CardDescription>
                      </CardHeader>
                    </Card>
                  </Link>
                ))}
              </div>
            )}
          </section>

          {/* Upcoming Events */}
          <section className="bg-navy-light/60">
            <div className="mx-auto w-full max-w-7xl px-4 py-10 md:px-6">
              <div className="mb-6 flex items-center justify-between">
                <h2 className="text-2xl font-bold text-navy">
                  {home.eventsTitle}
                </h2>
                <Link href="/events">
                  <Button variant="ghost" size="sm">
                    {home.eventsViewAll} →
                  </Button>
                </Link>
              </div>
              {data.events.length === 0 ? (
                <EmptyState message={t.common.empty} />
              ) : (
                <div className="grid gap-4 md:grid-cols-3">
                  {data.events.map((event) => (
                    <Link key={event.id} href={`/events/${event.id}`}>
                      <Card className="h-full transition-shadow hover:shadow-md">
                        <CardHeader>
                          <div className="flex items-center gap-2 text-sm font-semibold text-green">
                            <CalendarDays className="h-4 w-4" />
                            {formatDate(event.event_date, language)}
                          </div>
                          <CardTitle className="text-base leading-snug">
                            {language === "bn" && event.title_bn
                              ? event.title_bn
                              : event.title}
                          </CardTitle>
                          <CardDescription>{event.location}</CardDescription>
                        </CardHeader>
                      </Card>
                    </Link>
                  ))}
                </div>
              )}
            </div>
          </section>

          {/* Current Committee */}
          <section className="mx-auto w-full max-w-7xl px-4 py-10 md:px-6">
            <div className="mb-6 flex items-center justify-between">
              <h2 className="text-2xl font-bold text-navy">
                {home.committeeTitle}
              </h2>
              <Link href="/committee">
                <Button variant="ghost" size="sm">
                  {home.committeeViewAll} →
                </Button>
              </Link>
            </div>
            {data.current_committee === null ? (
              <EmptyState message={t.common.empty} />
            ) : (
              <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                {data.current_committee.positions.flatMap((position) =>
                  position.members.map((member) => (
                    <Card
                      key={`${position.id}-${member.full_name}`}
                      className="text-center"
                    >
                      <CardContent className="flex flex-col items-center gap-3 pt-6">
                        <span className="flex h-16 w-16 items-center justify-center rounded-full bg-navy-light text-lg font-bold text-navy">
                          {member.full_name.slice(0, 2)}
                        </span>
                        <p className="text-sm font-semibold text-navy">
                          {member.full_name}
                        </p>
                        <Badge variant="neutral">
                          {language === "bn" && position.title_bn
                            ? position.title_bn
                            : position.title}
                        </Badge>
                      </CardContent>
                    </Card>
                  )),
                )}
              </div>
            )}
          </section>

          {/* Gallery Preview */}
          <section className="mx-auto w-full max-w-7xl px-4 pb-12 md:px-6">
            <div className="mb-6 flex items-center justify-between">
              <h2 className="text-2xl font-bold text-navy">
                {home.galleryTitle}
              </h2>
              <Link href="/gallery">
                <Button variant="ghost" size="sm">
                  {home.galleryViewAll} →
                </Button>
              </Link>
            </div>
            {data.gallery_preview.length === 0 ? (
              <EmptyState message={t.common.empty} />
            ) : (
              <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                {data.gallery_preview.map((photo) => (
                  <Link key={photo.id} href="/gallery">
                    <Card className="overflow-hidden">
                      <div className="flex aspect-[4/3] flex-col items-center justify-center gap-2 bg-navy-light text-muted">
                        <ImageIcon className="h-8 w-8" />
                        <span className="px-2 text-center text-sm font-medium">
                          {photo.caption ?? photo.album_title}
                        </span>
                      </div>
                    </Card>
                  </Link>
                ))}
              </div>
            )}
            <p className="mt-6 flex items-center justify-center gap-2 text-center text-sm text-muted">
              <Users className="h-4 w-4" />
              {home.comingSoon}
            </p>
          </section>
        </>
      )}
    </main>
  );
}
