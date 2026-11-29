/**Create / edit committee form (Phase 15 Step 3).

Used inside a modal on the committees page. Marking a
committee current archives the previous current committee
of the same type — the form warns about that.
*/

"use client";

import { useState, type FormEvent } from "react";
import { useLanguage } from "@/lib/i18n/language-context";
import { ApiError } from "@/lib/api/client";
import type { Committee, CommitteeFormValues } from "@/lib/api/committees";
import { Button } from "@/components/ui/button";

const EMPTY: CommitteeFormValues = {
  name: "",
  name_bn: "",
  committee_type: "executive",
  term_start: "",
  term_end: "",
  is_current: false,
  description: "",
};

function valuesFrom(committee: Committee | null): CommitteeFormValues {
  if (committee === null) return EMPTY;
  return {
    name: committee.name,
    name_bn: committee.name_bn ?? "",
    committee_type: committee.committee_type,
    term_start: committee.term_start,
    term_end: committee.term_end,
    is_current: committee.is_current,
    description: committee.description ?? "",
  };
}

export function CommitteeForm({
  committee,
  onSave,
  onCancel,
}: {
  committee: Committee | null;
  onSave: (values: CommitteeFormValues) => Promise<void>;
  onCancel: () => void;
}) {
  const { t } = useLanguage();
  const [values, setValues] = useState<CommitteeFormValues>(() =>
    valuesFrom(committee),
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function set<K extends keyof CommitteeFormValues>(
    key: K,
    value: CommitteeFormValues[K],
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
        <span className={labelTextCls}>{t.admin.fullName} *</span>
        <input
          required
          value={values.name}
          onChange={(e) => set("name", e.target.value)}
          className={inputCls}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.fullNameBn}</span>
        <input
          value={values.name_bn}
          onChange={(e) => set("name_bn", e.target.value)}
          className={inputCls}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.committeeType} *</span>
        <select
          value={values.committee_type}
          onChange={(e) => set("committee_type", e.target.value)}
          className={inputCls}
        >
          <option value="executive">{t.admin.executive}</option>
          <option value="advisory">{t.admin.advisory}</option>
          <option value="other">{t.admin.otherType}</option>
        </select>
      </label>
      <div className="grid grid-cols-2 gap-4">
        <label className={labelCls}>
          <span className={labelTextCls}>{t.admin.termStart} *</span>
          <input
            required
            type="date"
            value={values.term_start}
            onChange={(e) => set("term_start", e.target.value)}
            className={inputCls}
          />
        </label>
        <label className={labelCls}>
          <span className={labelTextCls}>{t.admin.termEnd} *</span>
          <input
            required
            type="date"
            value={values.term_end}
            onChange={(e) => set("term_end", e.target.value)}
            className={inputCls}
          />
        </label>
      </div>
      <label className="flex flex-col gap-1.5">
        <span className={labelTextCls}>{t.admin.description}</span>
        <textarea
          value={values.description}
          onChange={(e) => set("description", e.target.value)}
          className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
          rows={2}
        />
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={values.is_current}
          onChange={(e) => set("is_current", e.target.checked)}
          className="h-5 w-5"
        />
        {t.admin.isCurrent}
      </label>
      {values.is_current ? (
        <p className="rounded-md bg-warning-light px-3 py-2 text-sm font-medium text-warning">
          {t.admin.isCurrentWarning}
        </p>
      ) : null}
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
