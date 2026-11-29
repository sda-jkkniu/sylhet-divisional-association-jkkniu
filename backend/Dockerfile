# Backend image (Phase 17 Step 1).
# Render builds this from ./backend (dockerContext) and runs it
# with $PORT set by the platform. Migrations run first so the
# container never serves an old schema.
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
