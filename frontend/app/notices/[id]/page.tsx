import { PagePlaceholder } from "@/components/layout/PagePlaceholder";

// Phase 5 D6 — route skeleton; real content arrives in Phase 9 and later.
// Sample notice ids prerender; other ids render on demand.
export async function generateStaticParams() {
  return [{ id: "notice-1" }, { id: "notice-2" }, { id: "notice-3" }];
}

export default async function Page({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <PagePlaceholder pageKey="noticeDetail" extra={id} />;
}
