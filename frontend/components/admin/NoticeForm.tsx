/**Create / edit notice form (Phase 15 Step 4).

Bilingual title and body, category, pin flag. Status is
changed from the list page buttons, not from this form.
*/

"use client";

import { useState, type FormEvent } from "react";
import { useLanguage } from "@/lib/i18n/language-context";
import { ApiError } from "@/lib/api/client";
import type { AdminNotice, NoticeFormValues } from "@/lib/api/notices";
import { Button } from "@/components/ui/button";

const EMPTY: NoticeFormValues = {
  title: "",
  title_bn: "",
  body: "",
  body_bn: "",
  category: "",
  is_pinned: false,
};

function valuesFrom(notice: AdminNotice | null): NoticeFormValues {
  if (notice === null) return EMPTY;
  return {
    title: notice.title,
    title_bn: notice.title_bn ?? "",
    body: notice.body ?? "",
    body_bn: notice.body_bn ?? "",
    category: notice.category ?? "",
    is_pinned: notice.is_pinned,
  };
}

export function NoticeForm({
  notice,
  onSave,
  onCancel,
}: {
  notice: AdminNotice | null;
  onSave: (values: NoticeFormValues) => Promise<void>;
  onCancel: () => void;
}) {
  const { t } = useLanguage();
  const [values, setValues] = useState<NoticeFormValues>(() =>
    valuesFrom(notice),
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function set<K extends keyof NoticeFormValues>(
    key: K,
    value: NoticeFormValues[K],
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
        <span className={labelTextCls}>{t.admin.noticeTitle} *</span>
        <input
          required
          value={values.title}
          onChange={(e) => set("title", e.target.value)}
          className={inputCls}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.noticeTitleBn}</span>
        <input
          value={values.title_bn}
          onChange={(e) => set("title_bn", e.target.value)}
          className={inputCls}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.noticeBody} *</span>
        <textarea
          required
          value={values.body}
          onChange={(e) => set("body", e.target.value)}
          className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
          rows={4}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.noticeBodyBn}</span>
        <textarea
          value={values.body_bn}
          onChange={(e) => set("body_bn", e.target.value)}
          className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
          rows={4}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.category}</span>
        <input
          value={values.category}
          onChange={(e) => set("category", e.target.value)}
          className={inputCls}
        />
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={values.is_pinned}
          onChange={(e) => set("is_pinned", e.target.checked)}
          className="h-5 w-5"
        />
        {t.admin.pinNotice}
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
