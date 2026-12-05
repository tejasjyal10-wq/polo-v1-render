# POLO AI v0.9 — Project Backup & Restore

## Implemented

- Added versioned project backup format `polo-project-backup` v1.
- Added project export for project metadata, characters, memory notes, and saved plans.
- Added validated project import with atomic SQLite transaction behavior.
- Added duplicate-backup protection through a persistent import ledger.
- Refused imports into an existing project instead of silently overwriting data.
- Preserved character IDs and validated character records with the existing CharacterCard contract.
- Explicitly excluded active and historical jobs from backup restoration.
- Added API endpoints for backup export and import under the protected `/api/v1/*` boundary.
- Added regression tests for round trips, duplicate imports, overwrite protection, invalid data rollback, and JSON serialization.

## Verification boundary

This release does not claim new video-model capabilities or live GPU generation. Existing v0.8 functionality remains unchanged except for version metadata, backup/restore support, and associated tests.
