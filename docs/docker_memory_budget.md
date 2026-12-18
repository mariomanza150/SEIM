# Docker memory budget (shared host)

SEIM shares a workstation whose **Docker Desktop memory is capped at about 12 GiB**. Other stacks (IDEs, local AI, browsers) need headroom. Keep the **steady-state SEIM envelope at about 3–4 GiB**.

## Target envelope

| Stack | Compose file | Steady-state budget (defaults) | Notes |
| :--- | :--- | :--- | :--- |
| Local-prod (self-hosted runner) | `docker-compose.local-prod.yml` | **~2.8–3.2 GiB** | db 512 + redis 128 + web 768 + celery 768 + beat 384 + toefl 256 (+ optional cloudflared 128 / autoheal 64) |
| Minimum (AWS / single host) | `docker-compose.prod.yml` | **~2.7–3.2 GiB** | db 512 + redis 160 + web 768 + celery 512 + beat 256 + nginx 128 + toefl 256 + fluentd 128 |
| Ultra-Lean | `docker-compose.lean.yml` | **~1.7 GiB** | Sized for `t4g.small` (2 GiB); combined worker+beat |

ClamAV (`--profile clamav`) adds roughly **1–1.5 GiB** and is **outside** the 3–4 GiB SEIM budget — leave it off on the shared host.

Blue-green rollout (#301) briefly doubles web + celery during switchover. On local-prod that can peak near **~4.5 GiB**. Abort if free host RAM is below the deploy script gate (default 1.5 GiB free).

## Compose knobs

Prefer **`mem_limit` / `mem_reservation`** (Compose-native). Swarm-only `deploy.resources` do not apply to ordinary `docker compose up` on Desktop.

Override per service via env (see `env.local-prod.example` / `env.prod.example`), for example:

```bash
WEB_MEM_LIMIT=768m
CELERY_MEM_LIMIT=512m
DB_MEM_LIMIT=512m
```

## Stability defaults (all production-ish Compose files)

- `restart: unless-stopped` on long-running services
- Healthchecks on data plane + app workers; `depends_on: condition: service_healthy` where applicable
- JSON-file log rotation: `max-size=10m`, `max-file=3`
- Floating major tags pinned to patch tags (`postgres:15.20-alpine`, `redis:7.2.17-alpine`, `nginx:1.25.5-alpine`)

## Related

- [Deployment guide](deployment.md) — AWS tiers
- [Production target matrix](notes/production-target-matrix.md) — larger campus sizing
- Open PRs that do **not** own this budget: #301 (Caddy/rollout), #302 (watch/rollback), #323 (Redis auth healthcheck + production settings), #327 (dev port bind)
