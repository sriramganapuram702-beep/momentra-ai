# MOMENTRA AI

**Every Moment. Every Memory. Found.**

MOMENTRA AI is a production-oriented AI-powered event photography discovery and management SaaS platform built for commercial photographers, wedding studios, universities, and corporate event organizers.

## Architecture Overview

- **`apps/web`** — Next.js (App Router), React, TypeScript, Tailwind CSS, TanStack Query, React Hook Form, Zod
- **`apps/api`** — FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic migrations, PostgreSQL + `pgvector`
- **`apps/worker`** — Celery + Redis background image pipeline & OpenCV/ONNX computer vision engine
- **`infra`** — Docker Compose stack (`pgvector/pgvector:pg16`, Redis 7, API, Worker, Web)

## Quick Start (Local Development)

1. Copy `.env.example` to `.env` and configure your secrets and external provider keys (PostgreSQL, Redis, Resend/SMTP, S3/R2, Stripe/Razorpay).
2. Copy `apps/web/.env.local` (or set `NEXT_PUBLIC_API_URL=http://localhost:8000`).
3. Start the Backend API:
   ```bash
   cd apps/api
   uvicorn app.main:app --reload --port 8000
   ```
4. Start the Frontend Web App:
   ```bash
   cd apps/web
   npm run dev
   ```
5. Or run the full containerized production stack:
   ```bash
   docker compose -f infra/docker-compose.yml up --build
   ```

## Required External Services for Production

- **Database**: Managed PostgreSQL 16+ with `pgvector` extension enabled (`DATABASE_URL`).
- **Cache & Queue**: Managed Redis (`REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`).
- **Email OTP**: Resend (`RESEND_API_KEY`) or production SMTP (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`).
- **Object Storage**: AWS S3, Cloudflare R2, or S3-compatible bucket (`S3_BUCKET_NAME`, `S3_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`).
- **Payments**: Stripe (`STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`) or Razorpay (`RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`).

## Privacy & Biometric Safeguards

- Biometric matching requires explicit informed consent from adults (18+).
- Minors (under 18) are never processed biometrically and receive a non-biometric album browsing mode.
- Embeddings are strictly isolated per `event_id`.
- Temporary selfies are purged automatically after search completion.
