# MOMENTRA AI — Automated Test & Verification Report

## 1. Backend Test Suite (`pytest -v` in `apps/api`)

Executed against isolated SQLite test database + local storage in `apps/api/tests/conftest.py`.
Note: In `test_auth.py`, `test_end_to_end_pipeline.py`, and `test_security_and_isolation.py`, email OTP delivery (`email_service.send_otp_email`) was patched with a test capture callback to verify real generated 6-digit OTPs, and `enqueue_photo_processing` was bypassed in favor of calling `process_photo_job` synchronously for deterministic assertions.

**Result:** `6 passed in 7.61s` (`Command exited with code 0`).

- `tests/test_health.py::test_health_and_readiness` — Verified `/api/v1/health` (`200 OK`) and `/api/v1/health/ready` (`200 OK`, `database.connected=True`, `registered_tables >= 23`).
- `tests/test_health.py::test_public_plans_and_contact` — Verified 4 seeded SaaS plans (`free`, `starter`, `professional`, `business`) and `POST /api/v1/public/contact` ticket persistence.
- `tests/test_auth.py::test_photographer_otp_lifecycle_and_data_persistence` — Verified 6-digit OTP generation without response leakage, 60s resend cooldown (`429`), wrong OTP attempt tracking (`401`), single-use OTP consumption, HttpOnly session cookie, role mismatch guard (`403`), logout session revocation, re-login preserving exact `user.id` and `studio_name`, and account deletion (`DELETE /api/v1/auth/account`).
- `tests/test_auth.py::test_otp_expiry_rejected` — Verified expired OTP rejection (`400 otp_expired`).
- `tests/test_end_to_end_pipeline.py::test_full_photographer_to_attendee_workflow` — Verified event creation, QR PNG generation, bulk upload initiation + SHA-256 duplicate detection, signed PUT upload, OpenCV face detection + Pillow thumbnailing (`process_photo_job`), minor (`<18`) biometric block (`403 minor_biometric_prohibited`) with non-biometric browse fallback (`200 OK`), adult consented selfie search (`temp_selfie_purged_at` set, `matches_found >= 1`), favorite persistence, watermarked single download, batch ZIP download, and live dashboard metrics.
- `tests/test_security_and_isolation.py::test_event_isolation_and_rbac_and_admin_controls` — Verified cross-photographer access denial (`403`), strict event-level vector isolation (`0` cross-event matches), collaborator role permissions (`uploader` cannot edit event settings), unconfigured paid checkout protection (`503 payment_provider_unconfigured`), and Super Admin overview + user suspension (with immediate session revocation) + restoration.

## 2. Database Migration Verification (`alembic upgrade head`)

- Generated `apps/api/alembic/versions/11541f800f64_initial_schema.py` covering all 24 normalized tables.
- Executed `alembic upgrade head` against a clean database (`ALEMBIC_UPGRADE_HEAD_OK`, exit code `0`).

## 3. Frontend TypeScript & Production Build (`npm run typecheck && npm run build`)

- `tsc --noEmit` — `0` errors.
- `next build` — Compiled and built all 18 routes (`/` + public pages + `/auth/*` + `/photographer`, `/photographer/events/[eventId]`, `/attendee`, `/attendee/events/[code]`, `/admin`), exit code `0`.

## 4. Live Full-Stack HTTP Probe

- Started `uvicorn app.main:app` on port `8011` and `next start` on port `3011`:
  - `/api/v1/health/ready`: `status=ready`, `registered_tables=24`
  - `/api/v1/public/plans`: `4` plans returned
  - `/`: `200`, `/photographer`: `200`, `/attendee`: `200`
