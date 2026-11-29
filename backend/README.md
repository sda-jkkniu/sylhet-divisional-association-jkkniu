# SDA Backend — FastAPI

Backend for the Sylhet Divisional Association – JKKNIU website and
Association Management System.

## Phase 6 — Backend Foundation

- **D1:** FastAPI project scaffold (`app/main.py`, `app/core/`, `app/api/`, `app/db/`)
- **D2:** Environment configuration via `pydantic-settings` (`app/core/config.py`)

## Setup (Cloud Workspace / local development)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env   # then fill in real values locally — never commit .env
uvicorn app.main:app --reload --port 8000
```

- API root: http://localhost:8000/
- Interactive docs: http://localhost:8000/docs

## Project layout

```text
backend/
├── app/
│   ├── main.py          # FastAPI app entry point
│   ├── core/
│   │   └── config.py    # Settings from environment variables
│   ├── api/             # API routers (versioned under /api/v1 — Phase 6 D6)
│   └── db/              # Database session/engine (Phase 6 D3)
├── requirements.txt
└── README.md
```

## Notes

- No real secrets, passwords or API keys are stored in this repository.
  Copy `.env.example` to `.env` and keep `.env` out of GitHub (see `.gitignore`).
- Database tables/migrations arrive in Phase 7; authentication/RBAC in Phase 8.
