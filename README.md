# 📸 MOMENTRA AI — AI-Powered Event Photography Discovery & Management Platform

[![Live 24/7 App](https://img.shields.io/badge/▲_LIVE_24%2F7_APP-MOMENTRA--AI.VERCEL.APP-10B981?style=for-the-badge)](https://momentra-ai.vercel.app)
![Next.js](https://img.shields.io/badge/NEXT.JS-15-000000?style=for-the-badge&logo=nextdotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/TYPESCRIPT-5-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/FASTAPI-PYTHON_3.12-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/POSTGRESQL-PGVECTOR-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/TAILWIND-3.4-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)

> 🌐 **Live 24/7 Website:** https://momentra-ai.vercel.app
>
> **MOMENTRA AI** (*"Every Moment. Every Memory. Found."*) is deployed 24/7 on Vercel's global network with Neon PostgreSQL (`pgvector`), Neon S3 cloud object storage, and real-time email OTP verification delivered straight to your phone and desktop Gmail!

---

## ✨ Features

- 📸 **Photographer Studio & Event Management:**
  - Create and manage unlimited events (within plan limits) across weddings, graduations, college festivals, corporate summits, and sports events.
  - Auto-generate unique Event IDs, shareable event URLs, scannable QR codes, watermarks, custom branding, and download permission controls.
- 📦 **Direct-to-Cloud Bulk Photo Uploads:**
  - Drag-and-drop multi-photo uploads streamed directly to Neon S3 object storage via presigned URLs.
  - SHA-256 duplicate detection, thumbnail generation, original-quality preservation, and live per-file upload progress.
- 🤖 **Intelligent AI Face Detection & Matching:**
  - Automated multi-face detection and vector embedding indexing per event in PostgreSQL `pgvector`.
  - Event-isolated similarity search with confidence scoring, false-match reporting, and human review workflows.
- 📱 **Mobile-First Attendee Discovery & QR Experience:**
  - Scan event QR codes from any phone or enter an Event ID to preview event details.
  - Guided front-facing selfie capture (or image upload) after explicit biometric consent, responsive matching gallery, full-screen preview, favorites, search history, and single or ZIP downloads.
- 🔐 **Real Email OTP Authentication & Persistent Accounts:**
  - Live 6-digit OTP email delivery powered by Gmail SMTP & Resend with 5-minute expiry, 60-second resend cooldown, attempt limits, and salted hashing.
  - Persistent signed `HttpOnly` sessions, **My Events**, **User Profile**, and **Logout** backed permanently by cloud PostgreSQL across devices and logins.
- 🛡️ **Biometric Privacy & Role-Based Security:**
  - Explicit 18+ informed consent before any biometric matching, with a non-biometric album browsing path for younger attendees.
  - Strict event-level isolation, automatic temporary selfie cleanup, data deletion requests, and RBAC across `SUPER_ADMIN`, `PHOTOGRAPHER`, and `ATTENDEE`.
- 📊 **Real-Time Analytics, Collaboration & Subscriptions:**
  - Live metrics from PostgreSQL tracking events conducted, photos per event, detected faces, attendee searches, downloads, and cloud storage utilization.
  - Multi-photographer event collaboration permissions and configurable **Free / Starter / Professional / Business** subscription plans.
- 🌗 **Dark / Light Mode:**
  - Refined dark navy & studio light UI with seamless switching via `next-themes`.

---

## 🛠️ Tech Stack

- **Frontend:** Next.js 15 (App Router), React 19, TypeScript 5
- **Styling & UI:** Tailwind CSS 3.4, Lucide React, React Hook Form, Zod, TanStack Query
- **Backend API:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic
- **AI & Computer Vision:** OpenCV (`opencv-python-headless`), NumPy, `pgvector` similarity indexing
- **Database:** Managed Neon PostgreSQL (`pgvector` extension, 25 normalized tables)
- **Cloud Storage:** Neon S3-compatible Object Storage (presigned uploads & signed downloads)
- **Background Workers:** Celery + Redis (`apps/worker`) with inline serverless pipeline fallback
- **Email Delivery:** Gmail SMTP + Resend integration
- **Hosting:** Vercel Global Network (`apps/web` + `apps/api`) & Neon Cloud (24/7 Uptime)

---

## 🚀 Live Access & Quick Start

### 🌐 Access Live (No Installation Needed)

Visit **https://momentra-ai.vercel.app** from any phone, tablet, or PC:
- **Photographer Workspace:** https://momentra-ai.vercel.app/auth/photographer
- **Attendee Photo Finder:** https://momentra-ai.vercel.app/auth/attendee
- **API Health & Readiness:** https://momentra-ai.vercel.app/api/v1/health/ready

### Local Development

1. Clone the repository:
   ```bash
   git clone https://github.com/sriramganapuram702-beep/momentra-ai.git
   cd momentra-ai
   ```
2. Configure environment variables:
   - Copy `.env.example` to `.env` and fill in your PostgreSQL (`DATABASE_URL`), S3 storage, `SECRET_KEY`, and SMTP/Resend credentials.
3. Start the Backend API:
   ```bash
   cd apps/api
   pip install -r requirements.txt
   alembic upgrade head
   uvicorn app.main:app --reload --port 8000
   ```
4. Start the Frontend Web App (in a second terminal):
   ```bash
   cd apps/web
   npm install
   npm run dev
   ```
5. Or run the full containerized stack with Docker Compose:
   ```bash
   docker compose -f infra/docker-compose.yml up --build
   ```
