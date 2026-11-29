/**Create / edit news form (Phase 15 Step 4).

Bilingual title and body, optional slug (auto-generated
from the title when left empty). Status is changed from
the list page buttons, not from this form.
*/

"use client";

import { useState, type FormEvent } from "react";
import { useLanguage } from "@/lib/i18n/language-context";
import { ApiError } from "@/lib/api/client";
import type { AdminNews, NewsFormValues } from "@/lib/api/news";
import { Button } from "@/components/ui/button";

const EMPTY: NewsFormValues = {
  title: "",
  title_bn: "",
  slug: "",
  body: "",
  body_bn: "",
};

function valuesFrom(article: AdminNews | null): NewsFormValues {
  if (article === null) return EMPTY;
  return {
    title: article.title,
    title_bn: article.title_bn ?? "",
    slug: article.slug,
    body: article.body ?? "",
    body_bn: article.body_bn ?? "",
  };
}

export function NewsForm({
  article,
  onSave,
  onCancel,
}: {
  article: AdminNews | null;
  onSave: (values: NewsFormValues) => Promise<void>;
  onCancel: () => void;
}) {
  const { t } = useLanguage();
  const [values, setValues] = useState<NewsFormValues>(() =>
    valuesFrom(article),
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function set<K extends keyof NewsFormValues>(
    key: K,
    value: NewsFormValues[K],
  ) {
    setValues((prev) => ({ ...prev, [key]: value }));
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await onSave(values);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  const inputCls =
    "h-11 w-full rounded-md border border-line bg-white px-3 text-base";
  const labelCls = "flex flex-col gap-1.5";
  const labelTextCls = "text-sm font-medium";

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-4">
      {error ? (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
          {error}
        </p>
      ) : null}
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.eventTitle} *</span>
        <input
          required
          value={values.title}
          onChange={(e) => set("title", e.target.value)}
          className={inputCls}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.eventTitleBn}</span>
        <input
          value={values.title_bn}
          onChange={(e) => set("title_bn", e.target.value)}
          className={inputCls}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.slug}</span>
        <input
          value={values.slug}
          onChange={(e) => set("slug", e.target.value)}
          className={inputCls}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.description} *</span>
        <textarea
          required
          value={values.body}
          onChange={(e) => set("body", e.target.value)}
          className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
          rows={4}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.descriptionBn}</span>
        <textarea
          value={values.body_bn}
          onChange={(e) => set("body_bn", e.target.value)}
          className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
          rows={4}
        />
      </label>
      <div className="flex gap-2">
        <Button type="submit" disabled={busy}>
          {busy ? t.admin.saving : t.admin.save}
        </Button>
        <Button type="button" variant="outline" onClick={onCancel}>
          {t.admin.cancel}
        </Button>
      </div>
    </form>
  );
}
