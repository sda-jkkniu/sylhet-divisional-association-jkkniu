/**Create / edit event form (Phase 15 Step 3).

Date-times are picked in the browser's local time (Dhaka
for the Founder) and sent with the +06:00 offset so the
backend stores the intended moment.
*/

"use client";

import { useState, type FormEvent } from "react";
import { useLanguage } from "@/lib/i18n/language-context";
import { ApiError } from "@/lib/api/client";
import type { AdminEvent, EventFormValues } from "@/lib/api/events";
import { Button } from "@/components/ui/button";

const EMPTY: EventFormValues = {
  title: "",
  title_bn: "",
  slug: "",
  description: "",
  description_bn: "",
  event_date: "",
  end_time: "",
  location: "",
  max_participants: "",
  registration_open: true,
};

/**"2026-12-15T10:00:00+06:00" -> "2026-12-15T10:00" in local time. */
export function toLocalInput(iso: string): string {
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours(),
  )}:${pad(d.getMinutes())}`;
}

/**"2026-12-15T10:00" -> "2026-12-15T10:00:00+06:00" (Dhaka time). */
function withOffset(localValue: string): string {
  return `${localValue}:00+06:00`;
}

function valuesFrom(event: AdminEvent | null): EventFormValues {
  if (event === null) return EMPTY;
  return {
    title: event.title,
    title_bn: event.title_bn ?? "",
    slug: event.slug,
    description: event.description ?? "",
    description_bn: event.description_bn ?? "",
    event_date: toLocalInput(event.event_date),
    end_time: event.end_time ? toLocalInput(event.end_time) : "",
    location: event.location ?? "",
    max_participants:
      event.max_participants === null ? "" : String(event.max_participants),
    registration_open: event.registration_open,
  };
}

export function EventForm({
  event,
  onSave,
  onCancel,
}: {
  event: AdminEvent | null;
  onSave: (values: EventFormValues) => Promise<void>;
  onCancel: () => void;
}) {
  const { t } = useLanguage();
  const [values, setValues] = useState<EventFormValues>(() =>
    valuesFrom(event),
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function set<K extends keyof EventFormValues>(
    key: K,
    value: EventFormValues[K],
  ) {
    setValues((prev) => ({ ...prev, [key]: value }));
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await onSave({
        ...values,
        event_date: withOffset(values.event_date),
        end_time: values.end_time ? withOffset(values.end_time) : "",
      });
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
        <span className={labelTextCls}>{t.admin.description}</span>
        <textarea
          value={values.description}
          onChange={(e) => set("description", e.target.value)}
          className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
          rows={2}
        />
      </label>
      <label className={labelCls}>
        <span className={labelTextCls}>{t.admin.descriptionBn}</span>
        <textarea
          value={values.description_bn}
          onChange={(e) => set("description_bn", e.target.value)}
          className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
          rows={2}
        />
      </label>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <label className={labelCls}>
          <span className={labelTextCls}>{t.admin.eventDateTime} *</span>
          <input
            required
            type="datetime-local"
            value={values.event_date}
            onChange={(e) => set("event_date", e.target.value)}
            className={inputCls}
          />
        </label>
        <label className={labelCls}>
          <span className={labelTextCls}>{t.admin.endTime}</span>
          <input
            type="datetime-local"
            value={values.end_time}
            onChange={(e) => set("end_time", e.target.value)}
            className={inputCls}
          />
        </label>
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <label className={labelCls}>
          <span className={labelTextCls}>{t.admin.venue}</span>
          <input
            value={values.location}
            onChange={(e) => set("location", e.target.value)}
            className={inputCls}
          />
        </label>
        <label className={labelCls}>
          <span className={labelTextCls}>{t.admin.maxParticipants}</span>
          <input
            type="number"
            min={1}
            value={values.max_participants}
            onChange={(e) => set("max_participants", e.target.value)}
            className={inputCls}
          />
        </label>
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={values.registration_open}
          onChange={(e) => set("registration_open", e.target.checked)}
          className="h-5 w-5"
        />
        {t.admin.registrationOpen}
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
