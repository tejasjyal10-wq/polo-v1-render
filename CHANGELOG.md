# Changelog

## 0.9.0
- Added versioned project backup export/import for project metadata, characters, memory notes and saved plans.
- Added atomic SQLite restore with full pre-validation.
- Added duplicate-backup protection and refusal to overwrite existing projects.
- Excluded jobs from backup restoration so active work is never silently recreated.
- Added protected API endpoints for backup export and import.
- Added regression coverage for round trips, invalid backups, duplicate imports, overwrite protection and JSON serialization.


## 0.8.0
- Added optional shared Bearer-token authentication for all `/api/v1/*` routes.
- Used constant-time token comparison and standard 401 challenge responses.
- Kept `/health` publicly accessible for process monitoring.
- Documented safe configuration and the remaining lack of user-level/project-level authorization.
- Added API authentication regression tests; retained all v0.7 quality and pipeline behavior.

## 0.7.0
- Added a deterministic Scene Quality Auditor to the existing review council.
- Flag near-duplicate action beats and nearly identical visual prompts across scenes.
- Flag action descriptions with insufficient distinct detail.
- Added machine-readable finding codes and scene references for targeted repair.
- Expanded review tests while retaining all v0.6 regression tests.


## 0.6.0
- Added a shared World Bible and per-scene environment, lighting and prop continuity fields.
- Expanded scene prompts with world canon, character canon and prop/position continuity.
- Added automatic continuity-focused negative prompts while retaining user-supplied constraints.
- Added scene-aware ComfyUI workflow bindings and unresolved-placeholder preflight validation.
- Deduplicated repeated ComfyUI output artifacts and added a video runtime diagnostics endpoint.
- Preserved existing request compatibility through defaults and expanded regression tests.

## 0.5.0
- Added motion-beat prompt construction and scene-to-scene continuity bridges.
- Added configurable bounded ComfyUI render retries with exponential backoff and persisted external task IDs.
- Added durable per-scene progress metadata to full-story jobs.
- Added FFmpeg normalized re-encode fallback after stream-copy assembly fails.
- Fixed relative scene/output path resolution and mixed audio/silent clip assembly, with duration-bounded silence tracks.
- Validate input/output streams with FFprobe; do not report full-story success when final assembly fails.
- Persist an explicit assembly progress stage and retry failed assembly without re-rendering completed scenes.
- Make `/health` test SQLite connectivity instead of returning a hard-coded database status.
- Expanded regression coverage for assembly failure/success/retry, audio ordering, relative paths and invalid outputs.

## 0.4.0
- Added durable full-story planning and sequential scene rendering.
- Added restart-safe ComfyUI task polling and optional FFmpeg assembly.

## 0.3.0
- Added Deep Brain / Quick Brain planning, review council, SQLite character canon and durable jobs.
