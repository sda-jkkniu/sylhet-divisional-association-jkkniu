import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

// Temporary Phase 5 D1/D2 verification page.
// The full homepage (D5) replaces this in a later step.
export default function Home() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-6 px-4 py-16 text-center">
      <p className="rounded-full bg-navy-light px-4 py-1 text-sm font-medium text-navy">
        Phase 5 — Frontend Foundation
      </p>
      <h1 className="max-w-2xl text-3xl font-bold leading-snug text-navy sm:text-4xl">
        সিলেট বিভাগীয় সমিতি — জাককানইবি
      </h1>
      <p className="max-w-xl text-base leading-relaxed text-muted">
        Sylhet Divisional Association — Jatiya Kabi Kazi Nazrul Islam
        University. Official website and Association Management System.
      </p>
      <div className="flex flex-wrap items-center justify-center gap-3">
        <Button>সদস্য হও</Button>
        <Button variant="accent">নোটিশ দেখুন</Button>
        <Button variant="outline">আমাদের সম্পর্কে</Button>
      </div>
      <Card className="w-full max-w-md text-left">
        <CardHeader>
          <CardTitle>নোটিশ</CardTitle>
          <CardDescription>Design System যাচাই — Card ও Badge</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          <Badge variant="active">সক্রিয়</Badge>
          <Badge variant="pending">অপেক্ষমাণ</Badge>
          <Badge variant="review">পর্যালোচনাধীন</Badge>
          <Badge variant="rejected">বাতিল</Badge>
        </CardContent>
      </Card>
      <p className="text-sm text-muted">
        Design System: Navy #0F2A44 · Green #2E7D5B · Noto Sans Bengali + Inter
      </p>
    </main>
  );
}
