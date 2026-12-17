# MOMENTRA AI — Biometric Privacy & Compliance Architecture

## Core Safeguards Enforced in Code

1. **Explicit Informed Consent**: Adult attendees (18+) must review collection, purpose, retention, and deletion disclosures and grant explicit consent recorded in `consent_records` before any selfie matching occurs.
2. **Minor Protection (Under 18)**: Attendees who do not confirm age 18+ are strictly blocked at the backend (`403 minor_biometric_prohibited`) from biometric selfie search and routed to `/api/v1/attendees/events/{event_id}/browse` for non-biometric album browsing.
3. **Purpose Limitation & Event Isolation**: Facial embeddings are partitioned per `event_id` and never queried across events or used for advertising/profiling.
4. **Immediate Selfie Purge**: Temporary search selfies are deleted immediately upon completing the vector query (`SearchSession.temp_selfie_purged_at` timestamp persisted in DB).
5. **Withdrawal & Deletion**: Attendees can withdraw consent per event (`/consent/withdraw`), purge biometric search history (`/attendees/data-deletion`), or delete their entire account (`DELETE /api/v1/auth/account`).

## Legal Review Notice

Before commercial launch in regulated jurisdictions (e.g., Illinois BIPA, EU GDPR Article 9, India DPDP Act), qualified legal counsel should review the consent wording, retention windows, and data-processing agreements for your specific target regions.
