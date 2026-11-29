# Contributing

## Rules

1. Work on only ONE phase at a time. Never start the next phase without the Founder's explicit approval (`APPROVE PHASE [N] — START NEXT PHASE`).
2. Implement only approved scope. Never claim something works untested.
3. Use feature branches and Pull Requests. No direct push to the `main` branch without approval.
   - `main` — production
   - `develop` — main working branch
   - `feature/*` — new work
   - `fix/*` — bug fixes
4. Write meaningful commit messages.
5. **Never commit secrets.** Never commit `.env`, database passwords, API keys, or tokens. Use `.env.example` for variable names only.
6. **Mock data only** until real data collection is officially authorised.
7. Never expose private student information (phone, email, University Student ID, District, Upazila, personal address).
8. Every database change needs a reviewed Alembic migration.
9. Update the documentation after each phase, and update `CHANGELOG.md` for every release.

## Getting Started

- See `README.md` for the technology stack and project structure.
- Local setup on Windows PC is deferred (Mobile-Only Workflow). Development currently happens in the Muse Cloud Workspace.
- Copy `.env.example` to `.env` and fill in the real values locally. Never commit `.env`.
