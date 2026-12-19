# Database restore runbook

Operator procedure to restore PostgreSQL from a verified custom-format (`pg_dump -Fc`) backup. Use placeholders only — never commit real hostnames, IPs, emails, or credentials.

**Related:** [deployment.md](deployment.md) (daily S3 backups + encrypted offsite), [docker_memory_budget.md](docker_memory_budget.md), pre-migrate dump verification in `scripts/deploy-local-prod.ps1` (#329). Image-only rollback (#302) **never** restores the DB.

**Encrypted dumps:** decrypt with `age -d -i "$AGE_IDENTITY_FILE"` (or run `scripts/test_backup_restore_verify.sh file.dump.age`) before the steps below. Never commit age identities.

## Before you start

1. Confirm the incident needs a **data** restore (not an image rollback to `last-good`).
2. Pick the dump: local-prod host dir (`SEIM_DB_BACKUP_DIR`, default `backups/local-prod/seim_prod-*.dump`) or S3 (`s3://$AWS_BACKUP_BUCKET/db_backups/`).
3. Verify the archive **before** dropping data:
   ```bash
   # Size gate (tune threshold for your dataset; deploy default is 1024 bytes)
   wc -c ./restore.dump
   # TOC must list schemas/tables
   docker exec -i "$POSTGRES_CONTAINER" pg_restore --list - < ./restore.dump | head
   ```
4. Announce maintenance; stop writers (web/celery) so nothing migrates or writes mid-restore.
5. Keep a second copy of the dump outside the volume you are about to wipe.

### Container / Compose map

| Profile | Compose file | Postgres service / container | DB name (default) | App user (default) |
| :--- | :--- | :--- | :--- | :--- |
| Local-prod | `docker-compose.local-prod.yml` | `db` / `seim-db-local-prod` | `seim_prod` | `seimuser` |
| Ultra-Lean | `docker-compose.lean.yml` | `postgres` / `seim-postgres-lean` | `seim` | `seimuser` |
| Minimum | `docker-compose.prod.yml` | `db` / `seim-db-prod` | `seim` | `seimuser` |

Set passwords from the host env file / secrets (`DB_PASSWORD`, `POSTGRES_PASSWORD`, or `secrets/db_password.txt`) — never paste them into the repo.

## A. Fetch the dump

**From the deploy host (local-prod):**

```bash
# Example path only — adjust SEIM_DB_BACKUP_DIR on the runner
ls -lt backups/local-prod/seim_prod-*.dump | head
cp backups/local-prod/seim_prod-YYYYMMDDTHHMMSSZ.dump ./restore.dump
```

**From S3 (Ultra-Lean / Minimum):**

```bash
aws s3 cp "s3://${AWS_BACKUP_BUCKET}/db_backups/seim_YYYYMMDDTHHMMSSZ.dump" ./restore.dump \
  --region "${AWS_S3_REGION_NAME:-us-east-1}"
```

Re-run the size + `pg_restore --list` checks on `./restore.dump`.

## B. Quiesce the app

```bash
# Local-prod example (project name matters)
docker compose -p seim-localprod -f docker-compose.local-prod.yml --env-file .env.local-prod \
  stop web celery celery-beat

# Lean / Minimum: stop web and celery (+ beat/nginx as needed)
docker compose -f docker-compose.lean.yml --env-file .env.lean stop web celery
# docker compose -f docker-compose.prod.yml --env-file .env.prod stop web celery celery-beat
```

Leave Postgres running.

## C. Restore into the live database

Custom-format restore (destructive clean of objects owned by the dump):

```bash
export POSTGRES_CONTAINER=seim-db-local-prod   # or seim-postgres-lean / seim-db-prod
export POSTGRES_USER=seimuser
export POSTGRES_DB=seim_prod                   # seim on lean/prod

# Optional: drop connections
docker exec -i "$POSTGRES_CONTAINER" \
  psql -U "$POSTGRES_USER" -d postgres -c \
  "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${POSTGRES_DB}' AND pid <> pg_backend_pid();"

docker exec -i "$POSTGRES_CONTAINER" \
  pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --role="$POSTGRES_USER" \
  < ./restore.dump
```

If `pg_restore` exits non-zero, read the errors: many “does not exist” notices with `--clean --if-exists` are OK; hard failures (I/O, bad archive) are not. Do **not** delete `./restore.dump` until smoke checks pass.

### Alternate: restore into an empty database

Safer when the schema is badly corrupted:

```bash
docker exec -i "$POSTGRES_CONTAINER" \
  psql -U "$POSTGRES_USER" -d postgres -c "CREATE DATABASE seim_restore OWNER ${POSTGRES_USER};"
docker exec -i "$POSTGRES_CONTAINER" \
  pg_restore -U "$POSTGRES_USER" -d seim_restore --no-owner --role="$POSTGRES_USER" < ./restore.dump
# Point DATABASE_URL at seim_restore, smoke-test, then rename/swap databases during a freeze.
```

## D. Schema align + bring the stack back

```bash
# Prefer the one-shot migrate profile on local-prod (same image tag you will run)
docker compose -p seim-localprod -f docker-compose.local-prod.yml --env-file .env.local-prod \
  --profile migrate run --rm migrate

# Or inside the web image on lean/prod
# docker compose -f docker-compose.prod.yml --env-file .env.prod run --rm web \
#   python manage.py migrate --noinput
```

Start app services and wait for health:

```bash
docker compose -p seim-localprod -f docker-compose.local-prod.yml --env-file .env.local-prod \
  up -d --no-build web celery celery-beat
curl -fsS "http://127.0.0.1:${CADDY_HTTP_PORT:-8020}/health/"
```

## E. Smoke checks

- `/health/` and `/health/live/` return 200
- Staff can open the SPA (`/seim/`) and load one known application/document row
- Celery: `docker compose … exec celery celery inspect ping`
- Compare row counts for a critical table if you have a pre-incident baseline

## F. Media / object storage

DB restore does **not** roll back S3/local media. If documents are missing:

- Local volumes: restore from your media backup process (see admin/troubleshooting guides)
- S3: use versioning / lifecycle restore on `AWS_STORAGE_BUCKET_NAME` (bucket name from env — not committed)

## G. Recommended (RDS) note

Prefer RDS automated backups / PITR when using the split tier. Portable `pg_dump` files remain useful for offline drills; follow AWS restore-to-new-instance then repoint `DATABASE_URL`.

## Drill cadence

Run a **non-production** restore drill at least quarterly: copy a dump → restore to a throwaway Compose project or empty DB → migrate → health. Record RPO/RTO with stakeholders.

## Owner checklist (manual)

- [ ] Confirm which dump (timestamp) and which Compose profile
- [ ] Verify dump (size + `pg_restore --list`) before stopping writers
- [ ] Quiesce web/celery; restore; migrate; health
- [ ] Decide whether media/object storage needs a parallel restore
- [ ] Do **not** enable the agent-loops runner for this procedure
