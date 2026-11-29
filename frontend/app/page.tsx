"use client";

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
import {
  sampleCommittee,
  sampleEvents,
  sampleGallery,
  sampleNotices,
  sampleStats,
} from "@/lib/data/placeholder";

// Phase 5 D5 — Homepage skeleton per approved Phase 3 wireframes.
// Content is placeholder sample data; real content arrives in Phase 9/14.
export default function Home() {
  const { language, t } = useLanguage();
  const home = t.home;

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

      {/* Quick Stats */}
      <section className="mx-auto w-full max-w-7xl px-4 py-10 md:px-6">
        <h2 className="mb-6 text-center text-2xl font-bold text-navy">
          {home.statsTitle}
        </h2>
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {sampleStats.map((stat) => (
            <Card key={stat.key} className="text-center">
              <CardContent className="pt-6">
                <p className="text-3xl font-bold text-navy">{stat.value}</p>
                <p className="mt-1 text-sm text-muted">
                  {home[stat.labelKey as keyof typeof home] as string}
                </p>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>

      {/* Latest Notices */}
      <section className="mx-auto w-full max-w-7xl px-4 pb-10 md:px-6">
        <div className="mb-6 flex items-center justify-between">
          <h2 className="text-2xl font-bold text-navy">{home.noticesTitle}</h2>
          <Link href="/notices">
            <Button variant="ghost" size="sm">
              {home.noticesViewAll} →
            </Button>
          </Link>
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          {sampleNotices.map((notice) => (
            <Link key={notice.id} href={`/notices/${notice.id}`}>
              <Card className="h-full transition-shadow hover:shadow-md">
                <CardHeader>
                  <div className="flex items-start justify-between gap-2">
                    <CardTitle className="text-base leading-snug">
                      {notice.title[language]}
                    </CardTitle>
                    {notice.isNew ? (
                      <Badge variant="active">{home.newBadge}</Badge>
                    ) : null}
                  </div>
                  <CardDescription>{notice.date}</CardDescription>
                </CardHeader>
              </Card>
            </Link>
          ))}
        </div>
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
          <div className="grid gap-4 md:grid-cols-3">
            {sampleEvents.map((event) => (
              <Card key={event.id}>
                <CardHeader>
                  <div className="flex items-center gap-2 text-sm font-semibold text-green">
                    <CalendarDays className="h-4 w-4" />
                    {event.date}
                  </div>
                  <CardTitle className="text-base leading-snug">
                    {event.title[language]}
                  </CardTitle>
                  <CardDescription>{event.venue[language]}</CardDescription>
                </CardHeader>
              </Card>
            ))}
          </div>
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
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {sampleCommittee.map((member) => (
            <Card key={member.initials} className="text-center">
              <CardContent className="flex flex-col items-center gap-3 pt-6">
                <span className="flex h-16 w-16 items-center justify-center rounded-full bg-navy-light text-lg font-bold text-navy">
                  {member.initials}
                </span>
                <p className="text-sm font-semibold text-navy">
                  {member.position[language]}
                </p>
                <Badge variant="neutral">{home.comingSoon}</Badge>
              </CardContent>
            </Card>
          ))}
        </div>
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
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {sampleGallery.map((photo) => (
            <Link key={photo.id} href="/gallery">
              <Card className="overflow-hidden">
                <div className="flex aspect-[4/3] flex-col items-center justify-center gap-2 bg-navy-light text-muted">
                  <ImageIcon className="h-8 w-8" />
                  <span className="px-2 text-center text-sm font-medium">
                    {photo.caption[language]}
                  </span>
                </div>
              </Card>
            </Link>
          ))}
        </div>
        <p className="mt-6 flex items-center justify-center gap-2 text-center text-sm text-muted">
          <Users className="h-4 w-4" />
          {home.comingSoon}
        </p>
      </section>
    </main>
  );
}
