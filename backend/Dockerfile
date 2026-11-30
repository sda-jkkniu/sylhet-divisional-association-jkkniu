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

# Proxy trust (Batch 1): Render terminates TLS at its load balancer
# and forwards the real client IP in X-Forwarded-For. Uvicorn only
# trusts that header from peers in --forwarded-allow-ips. Render's
# proxy connects from its internal network (10.0.0.0/8 —
# community-verified on Render; Render publishes no fixed proxy IP
# list) and appends to X-Forwarded-For instead of overwriting it, so
# trusting "*" would let a client forge the leftmost entry. Uvicorn
# 0.34 walks the header from the right and takes the first untrusted
# address, so a spoofed leftmost value is ignored. 127.0.0.1 keeps
# local direct runs working. If Render ever moves its proxy out of
# 10.0.0.0/8, the header is ignored and rate limits fall back to the
# proxy IP (all users share one bucket) — authentication itself never
# depends on the client IP.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='10.0.0.0/8,127.0.0.1'"]
