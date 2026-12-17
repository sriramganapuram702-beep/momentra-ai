# MOMENTRA AI — Production Deployment Guide

## Option A: Managed Cloud (Vercel + Render + Managed Postgres + Redis + S3/R2)

1. **Database**: Provision Managed PostgreSQL 16+ (Neon, Supabase, RDS, or Render Postgres) and run `CREATE EXTENSION IF NOT EXISTS vector;`.
2. **Backend & Worker (`infra/render.yaml`)**: Deploy `apps/api` (FastAPI) and `apps/worker` (Celery) using `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `SECRET_KEY`, `RESEND_API_KEY` (or SMTP), `S3_*` credentials, and `STRIPE_*` / `RAZORPAY_*` keys.
3. **Database Migrations**: Run `alembic upgrade head` inside `apps/api`.
4. **Frontend (`apps/web`)**: Deploy to Vercel with `NEXT_PUBLIC_API_URL` pointing to your HTTPS FastAPI domain. Set `COOKIE_SECURE=true` and `CORS_ORIGINS=https://your-frontend-domain.com` on the API.

## Option B: Docker Compose (Single VM / Staging)

```bash
cp .env.example .env
# Edit .env with strong SECRET_KEY and provider credentials
docker compose -f infra/docker-compose.yml up --build -d
```

## Required Environment Variables Checklist

- `SECRET_KEY` (64+ char random string)
- `DATABASE_URL` (`postgresql+psycopg://...`)
- `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`
- `RESEND_API_KEY` or `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`
- `STORAGE_PROVIDER=s3`, `S3_BUCKET_NAME`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`
- `STRIPE_SECRET_KEY` or `RAZORPAY_KEY_ID` + `RAZORPAY_KEY_SECRET`
