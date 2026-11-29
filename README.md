# Sylhet Divisional Association – JKKNIU

Official website and Association Management System (AMS) for the **Sylhet Divisional Association, Jatiya Kabi Kazi Nazrul Islam University (JKKNIU), Bangladesh**.

- **GitHub Organization:** https://github.com/sda-jkkniu
- **Repository:** https://github.com/sda-jkkniu/sylhet-divisional-association-jkkniu (Private)
- **Project management:** SDA – Website Development HQ (Muse Space)

## Goal

A professional, secure, scalable, responsive, **bilingual (Bangla and English)** platform for students, members, committees, events and announcements — useful for future executive committees, not just the current one. **MVP Version 1.0 first**, advanced features later.

## Technology Stack

- **Frontend:** Next.js, TypeScript, Tailwind CSS, shadcn/ui
- **Backend:** Python, FastAPI, Pydantic, SQLAlchemy
- **Database:** PostgreSQL with Alembic migrations
- **Proposed deployment (Phase 17):** Vercel (frontend), Render or Railway (backend), Managed PostgreSQL, Cloudinary or S3-compatible media storage

## Project Structure

```
sylhet-divisional-association-jkkniu/
  frontend/     → Next.js app (Phase 5)
  backend/      → FastAPI app (Phase 6)
  docs/         → Technical documentation
  README.md
  CHANGELOG.md
  CONTRIBUTING.md
  .gitignore
  .env.example  → Variable names only — never put real values here
```

## Workflow

- **Current workflow:** Mobile-Only — Android phone + Muse Cloud Workspace. Windows PC local setup is deferred until a PC is available.
- **Phases:** Work on only ONE phase at a time. Never start the next phase without the Founder's explicit approval (`APPROVE PHASE [N] — START NEXT PHASE`).
- **Branches:** `main` (production), `develop`, `feature/*`, `fix/*`. No direct push to `main` without approval — use Pull Requests.
- **Status:** Phase 0 Approved, Phase 1 Approved, Phase 2 Approved, Phase 3 Approved, Phase 4 In Progress.

## Documents

- Project Charter v1.0 and Final SRS v1.0 (10 sections) — approved 2026-11-29.
- Phase 2 architecture and Phase 3 UI/UX design — approved 2026-11-29.

## Security

- Never commit `.env` or any secret to GitHub. See `.gitignore`.
- Mock data only until real data collection is officially authorised.
- See `CONTRIBUTING.md` for the full rules.
