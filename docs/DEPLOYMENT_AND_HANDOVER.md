# SDA Website — Production Deployment, Secret Rotation & Daily Backup Runbook

**Project:** Sylhet Divisional Association – JKKNIU website & Association
Management System, **MVP v1.0.0**
**Repository:** https://github.com/sda-jkkniu/sylhet-divisional-association-jkkniu
(PUBLIC repo — Vercel Hobby cannot deploy from a private organisation repo)
**Production frontend:** https://sylhet-divisional-association-jkkni.vercel.app
**Backend:** FastAPI + PostgreSQL (Neon) · **Frontend:** Next.js 16 + TypeScript
**Live database:** Neon, Singapore (ap-southeast-1), Postgres **18.7**, database
`neondb`, migration head `06e24a745f59`

> ⚠️ **Golden rule:** কখনো চ্যাটে, ইমেইলে বা GitHub-এ পাসওয়ার্ড, API key বা
> database connection string শেয়ার করবেন না। সব secret শুধু Render /
> Vercel / Neon ড্যাশবোর্ডে বসান।

---

## 1. Accounts you need (all free tier)

| Service | Used for | Free tier note |
|---|---|---|
| [Render](https://render.com) | Backend hosting (`sda-api`) | Free: spins down after ~15 min idle, first request is slow |
| [Vercel](https://vercel.com) | Frontend hosting | Hobby: auto-deploys from `main` |
| [Neon](https://neon.tech) | Production PostgreSQL | Free tier, Singapore region |
| [Cloudinary](https://cloudinary.com) | Gallery images, news covers, notice PDFs, membership documents | Free: 25 GB storage |
| [Resend](https://resend.com) | Approval + password-reset emails | Free: 100 emails/day, 3,000/month |

---

## 2. Deploy the backend on Render

1. Render Dashboard → **New → Blueprint** → connect the GitHub repo
   `sda-jkkniu/sylhet-divisional-association-jkkniu`, branch **`main`**.
   Render reads `render.yaml` from the repo root (service `sda-api`,
   Docker, free plan, health check `/api/v1/health`).
2. Set these **Environment Variables** in the Render service (values marked
   `sync: false` in `render.yaml` are NOT in the repo — you enter them):

   | Variable | Value / where to get it |
   |---|---|
   | `ENVIRONMENT` | `production` (already in render.yaml) |
   | `DATABASE_URL` | Neon connection string — Neon Dashboard → your project → Connection string (see §6) |
   | `JWT_SECRET_KEY` | Click **Generate** in Render — Render creates a strong secret nobody sees |
   | `ALLOWED_ORIGINS` | `https://sylhet-divisional-association-jkkni.vercel.app` |
   | `FRONTEND_URL` | `https://sylhet-divisional-association-jkkni.vercel.app` |
   | `CLOUDINARY_CLOUD_NAME` | Cloudinary Dashboard → Cloud name (§4) |
   | `CLOUDINARY_API_KEY` | Cloudinary Dashboard → API key (§4) |
   | `CLOUDINARY_API_SECRET` | Cloudinary Dashboard → API secret (§4) |
   | `RESEND_API_KEY` | Resend Dashboard → API Keys (§5) |

3. Deploy. The container runs `alembic upgrade head` first, then starts the
   API. Check **Logs** for `Application startup complete` and open
   `https://<your-render-url>/api/v1/health` — it must return `{"status": "ok"}`.
4. Copy the Render URL, e.g. `https://sda-api-xxxx.onrender.com` — you need
   it for Vercel (§3).

> If the app refuses to start in production, check the logs: it deliberately
> will NOT start with the dummy JWT secret or with localhost-only CORS
> (added in Phase 17 Step 1). That is a safety feature, not a bug.

---

## 3. Connect the frontend on Vercel

The Vercel project `sylhet-divisional-association-jkkniu-frontend` already
exists and auto-deploys every push to `main`.

1. Vercel Dashboard → project → **Settings → Environment Variables**.
2. Add **`NEXT_PUBLIC_API_URL`** = your Render URL from §2 step 4
   (e.g. `https://sda-api-xxxx.onrender.com`), Environment: **Production**.
3. **Deployments → ⋯ → Redeploy** the latest production deployment, so the
   new variable is baked into the build.
4. Open https://sylhet-divisional-association-jkkni.vercel.app — the homepage
   must load committees, events and notices from the live API.

---

## 4. Cloudinary (media storage)

1. Create a free account at https://cloudinary.com → Dashboard shows
   **Cloud name**, **API key**, **API secret**.
2. Paste the three values into the Render environment variables (§2).
3. Redeploy the Render service.
4. How it works: gallery images, news covers and notice PDFs are stored
   **public**; membership documents are stored **private** — they can only
   be downloaded through a signed URL that expires after 1 hour, and only
   by a reviewer (SA / GS / Student-Data-Manager). Without Cloudinary keys
   the app falls back to local disk (development only).

## 5. Resend (email)

1. Create a free account at https://resend.com → **API Keys → Create API Key**.
2. Paste it as `RESEND_API_KEY` in Render (§2) and redeploy.
3. Emails sent: (a) membership approval — bilingual (Bangla + English) with
   the one-time temporary password and login link; (b) password reset —
   link valid for 1 hour. Without a key the app logs a warning and
   continues (no crash), but members will NOT receive their password by
   email — the admin must copy it from the approval screen instead.
4. Free-tier sending domain: Resend lets you send from
   `onboarding@resend.dev` for testing; for production, verify your own
   domain in Resend (DNS records) and update `EMAIL_FROM` in Render.

---

## 6. Neon database — connection string & credential rotation

### Get the connection string
Neon Dashboard → project → **Connection Details** → copy the string. It
looks like:
`postgresql://neondb_owner:<password>@ep-xxx-pooler.c-5.ap-southeast-1.aws.neon.tech/neondb?sslmode=require`

### Rotate the credential (do this now — the old one was once pasted in chat)
1. Neon Dashboard → project → **Roles** (or Connection Details) →
   **Reset password** for role `neondb_owner`. Neon shows the new password
   once — copy it immediately.
2. Update `DATABASE_URL` in the **Render** service with the new string and
   redeploy Render (the backend restarts with the new credential).
3. Update the local copy: the workspace file `backend/.env` holds
   `NEON_DATABASE_URL`. Never paste the new string in chat — ask Muse for
   the secure-entry link and enter it there, or edit `backend/.env`
   yourself if you have access.
4. Verify: open the live site, log in as Super Admin, open
   `/admin/overview` — if the numbers load, the new credential works.

### Backup note
The Neon server runs **Postgres 18.7**. A `pg_dump` from Postgres 16
refuses to back it up (version mismatch) — always use pg_dump **18**
(see §8). A pre-cleanup backup from 2026-11-30 is kept at
`~/workspace/sda-backups/neon-2026-11-30-pre-cleanup.sql` (25 tables).

---

## 7. Super Admin password change

The Super Admin account is `geminirajibai@gmail.com`. It currently uses the
temporary password created during setup — **change it before opening the
site to everyone**:

1. Log in at the live site (or locally) as Super Admin.
2. Go to **My Account → Change Password** (`/account/change-password`).
3. Enter the current temporary password, then a new strong password
   (12+ characters, mixed letters/numbers/symbols). The system forces a
   password change on first login with a temporary password.
4. Log out and log back in with the new password to confirm.

> If the Super Admin password is ever lost, a database admin can create a
> new one with the backend script `python -m scripts.create_admin`
> (needs `PYTHONPATH=<backend dir>` and a new password from the terminal —
> never in chat). The formal Super Admin handover procedure is part of
> Phase 18.

---

## 8. Daily database backup & restore

Run from any computer with PostgreSQL client **18** installed
(`postgresql-client-18` on Ubuntu, from the PGDG repository).

### Backup (every day)
```bash
pg_dump "postgresql://neondb_owner:<password>@<neon-host>/neondb?sslmode=require" \
  --no-owner --no-privileges \
  -f "neon-backup-$(date +%Y-%m-%d).sql"
```
Keep the last 7 daily files and one file per week. Store them outside the
repo (never commit a backup — it contains password hashes).

### Restore (only if data is lost or corrupted)
```bash
# 1. Make a safety backup of the current (broken) database first.
# 2. Restore into a fresh Neon database/branch, then point DATABASE_URL at it:
psql "postgresql://neondb_owner:<password>@<neon-host>/neondb?sslmode=require" \
  -f neon-backup-YYYY-MM-DD.sql
```
Verify after restore: log in as Super Admin and check `/admin/overview`
counts (users, students, memberships) against the backup date.

---

## 9. Launch smoke test (run after every deploy)

| # | Check | Expected |
|---|---|---|
| 1 | Homepage loads | Committees, events, notices visible |
| 2 | `/directory` | Only consenting students, no phone/email shown |
| 3 | `/contact` | Submit a message → appears in `/admin/messages` |
| 4 | `/membership/apply` | 5-step form submits; status lookup finds it |
| 5 | Admin approves the test application | Member gets the approval email with temp password |
| 6 | Login with the temp password | Forced to change password, then `/account` + `/my-events` work |
| 7 | `/events/[id]` → Register | Registration appears in `/my-events`; admin can mark attended |
| 8 | `/forgot-password` | Reset email arrives within a few minutes |
| 9 | Log out, visit `/admin/overview` | Redirected to login (401) |
| 10 | `GET /api/v1/health` on Render | `{"status": "ok"}` |

Delete any test application / test message afterwards (Admin Panel).

---

## 10. Rollback

- **Frontend:** Vercel Dashboard → Deployments → pick the previous
  production deployment → **⋯ → Promote to Production**.
- **Backend:** Render Dashboard → service → **Deploys** → pick the
  previous deploy → **Redeploy**. (Database migrations are
  forward-only — a code rollback does not undo a migration.)
- **Database:** restore from the latest daily backup (§8).

---

## 11. Open work checklist (after v1.0.0)

- [ ] **OD-10** — Write the real Vision & Mission and History text
      (the pages currently say the text is being prepared).
- [ ] **Real logo** — upload via Admin Settings (currently a text logo).
- [ ] **OD-01** — Appoint a Backup Organisation Owner on GitHub.
- [ ] **GitHub token** — the fine-grained token used for pushes expires
      ~2026-12-06; create a new one before then.
- [ ] **Neon credential rotation** — see §6 (outstanding since 2026-11-29).
- [ ] **Cloudinary + Resend accounts** — create and enter keys (§4, §5).
- [ ] **Daily backup routine** — assign one person to run §8 every day.
- [ ] **Phase 18** — Documentation, team training and maintenance
      (Super Admin manual, Website Management Team SOP, handover procedure).

---

## 12. Where things live

- **Code:** `main` = production, `develop` = integration, `feature/*` =
  work in progress. Never push straight to `main` — only through a PR
  from `develop`, approved by the Founder.
- **Dashboard (management only, not the live site):** the SDA – Website
  Development HQ Space in Muse.
- **Local workspace:** `~/workspace/sylhet-divisional-association-jkkniu/`
  (backend `.venv`, `backend/.env` with local + Neon URLs — never committed).
- **Ops scripts:** `~/workspace/sda-e2e/` (E2E verification, Neon mock
  cleanup) and `~/workspace/sda-backups/` (pg_dump backups).
- **Tests:** `backend/` — 185 pytest tests, `ruff check` + `ruff format`
  clean; `frontend/` — `npm run lint`, `npm run build`, TypeScript clean,
  45 routes.
