# SDA Backend — FastAPI

Backend for the Sylhet Divisional Association – JKKNIU website and
Association Management System.

## Phase 6 — Backend Foundation

- **D1:** FastAPI project scaffold (`app/main.py`, `app/core/`, `app/api/`, `app/db/`)
- **D2:** Environment configuration via `pydantic-settings` (`app/core/config.py`)
- **D3:** PostgreSQL connection via SQLAlchemy (`app/db/session.py`, `check_database()`)
- **D4:** Health Check API (`app/api/v1/health.py`, `GET /api/v1/health`)
- **D5:** CORS (from `ALLOWED_ORIGINS`), security headers, 10 MB request limit
- **D6:** Versioned API structure (`app/api/v1/`, standard error format)
- **D7:** Automated tests (`tests/`, `pytest`) and lint/format (`ruff`)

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
- Health check: http://localhost:8000/api/v1/health
- Interactive docs: http://localhost:8000/docs

## Tests & lint

```bash
.venv/bin/python -m pytest -v   # 11 tests: health, CORS, security
.venv/bin/ruff check app tests conftest.py
.venv/bin/ruff format --check app tests conftest.py
```

PostgreSQL must be running locally for the health test that checks a
real database connection (`pg_ctlcluster 16 main start`).

## Project layout

```text
backend/
├── app/
│   ├── main.py          # FastAPI app entry point
│   ├── core/
│   │   └── config.py    # Settings from environment variables
│   ├── api/             # API routers, versioned under /api/v1
│   │   └── v1/           # v1 routers (health — D4; more in later phases)
│   └── db/              # Database session/engine (session.py — D3)
├── requirements.txt
└── README.md
```

## Notes

- No real secrets, passwords or API keys are stored in this repository.
  Copy `.env.example` to `.env` and keep `.env` out of GitHub (see `.gitignore`).
- Database tables/migrations arrive in Phase 7; authentication/RBAC in Phase 8.
