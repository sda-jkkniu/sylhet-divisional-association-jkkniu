/**Public contact page (Phase 16 Step 1).

Real form wired to ``POST /api/v1/public/contact`` with
bilingual client-side validation and a success
confirmation. Messages land in the admin inbox
(``/admin/messages``).
*/

"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { useLanguage } from "@/lib/i18n/language-context";
import { ApiError } from "@/lib/api/client";
import { submitContact } from "@/lib/api/contact";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export default function ContactPage() {
  const { t } = useLanguage();
  const f = t.contactForm;
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (!name.trim() || !email.trim() || !message.trim()) {
      setError(f.required);
      return;
    }
    if (!EMAIL_PATTERN.test(email.trim())) {
      setError(f.invalidEmail);
      return;
    }
    setBusy(true);
    try {
      await submitContact({
        name: name.trim(),
        email: email.trim(),
        subject: subject.trim(),
        message: message.trim(),
      });
      setSent(true);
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
    <main className="mx-auto w-full max-w-2xl flex-1 px-4 py-10 md:px-6">
      <h1 className="text-3xl font-bold text-navy">{f.title}</h1>
      <p className="mt-2 text-base text-muted">{f.intro}</p>

      {sent ? (
        <Card className="mt-6">
          <CardContent className="px-4 py-6">
            <p className="text-base font-medium text-green">{f.success}</p>
            <div className="mt-4">
              <Link href="/">
                <Button variant="outline">{t.nav.home}</Button>
              </Link>
            </div>
          </CardContent>
        </Card>
      ) : (
        <Card className="mt-6">
          <CardContent className="px-4 py-6">
            <form onSubmit={handleSubmit} className="flex flex-col gap-4">
              {error ? (
                <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
                  {error}
                </p>
              ) : null}
              <label className={labelCls}>
                <span className={labelTextCls}>{f.name} *</span>
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className={inputCls}
                  maxLength={150}
                />
              </label>
              <label className={labelCls}>
                <span className={labelTextCls}>{f.email} *</span>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className={inputCls}
                  maxLength={255}
                />
              </label>
              <label className={labelCls}>
                <span className={labelTextCls}>{f.subject}</span>
                <input
                  value={subject}
                  onChange={(e) => setSubject(e.target.value)}
                  className={inputCls}
                  maxLength={200}
                />
              </label>
              <label className={labelCls}>
                <span className={labelTextCls}>{f.message} *</span>
                <textarea
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  className="w-full rounded-md border border-line bg-white px-3 py-2 text-base"
                  rows={5}
                  maxLength={5000}
                />
              </label>
              <div>
                <Button type="submit" disabled={busy}>
                  {busy ? f.sending : f.send}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}
    </main>
  );
}
