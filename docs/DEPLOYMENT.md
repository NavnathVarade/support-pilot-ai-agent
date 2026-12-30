# Deployment

**Status:** no production deployment was performed for this project and none is claimed. This guide describes a single-host deployment that the repository is designed for; it has not been exercised on real infrastructure.

## Checklist
1. **TLS**: terminate HTTPS in front of the compose frontend (Caddy, Traefik, a cloud load balancer). Set `COOKIE_SECURE=true`, `ALLOWED_ORIGINS` and `FRONTEND_URL` to the public HTTPS origin.
2. **Secrets**: generate `SECRET_KEY` (≥32 random characters; production refuses the dev value), a strong `POSTGRES_PASSWORD`, and `OPENAI_API_KEY` via your secret manager. `.env` is git-ignored; never commit it.
3. **Environment**: `ENVIRONMENT=production` (disables API docs and demo seeding).
4. **Database**: use backups (pg_dump or managed snapshots) and test a restore. Upgrade with `alembic upgrade head` (the compose `migrate` service does it before the API starts). The `pgvector` extension must be available; pgvector ≥ 0.8 enables iterative index scans.
5. **Email**: configure SMTP, otherwise password-reset emails are not sent in production.
6. **First admin**: `python -m app.cli create-admin`. Do not seed demo data.
7. **Single API replica** is the tested topology. Multiple replicas are expected to work (rate limits and checkpoints live in Postgres; the recovery loop locks rows), but this was not tested.
8. **Monitoring**: scrape `/ready`; ship stdout logs; see LOGGING_AND_MONITORING.md.
9. **Uploads** are on a local volume; back it up with the database. Moving to object storage is not implemented.

## Known gaps to decide on before going live
No MFA, no automated data retention/erasure (PRIVACY_AND_DATA_HANDLING.md), documents parsed in-process, registration reveals whether an email exists, and `tenant_slug` permits open sign-up into any organisation (SECURITY.md). Real-model answer quality is unmeasured (EVALUATION_STRATEGY.md).
