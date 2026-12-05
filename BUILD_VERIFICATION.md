# POLO AI v0.8 Build Verification

## Automated checks

- API token authentication: missing/invalid token rejection, valid Bearer-token acceptance, public health route, and disabled-auth compatibility are covered by regression tests.

- Automated suite: **57 passed** (`python -m pytest -q`).
- Python syntax/bytecode check: `python -m compileall -q polo` passed.
- Project smoke script: `bash scripts/smoke_test.sh` passed (compile check plus automated suite).
- Scene Quality Auditor: tests near-duplicate actions, distinct scene actions and reviewer integration.
- Existing v0.6 coverage retained for World Bible review, fallback/recovery, character memory locks, queue persistence/concurrency, API contracts, SQLite health checks, Ollama and ComfyUI adapters, workflow preflight, scene retries/resumability, continuity prompts and FFmpeg assembly.

## Live integration boundaries

- Live Ollama inference is **not verified**. Mock protocol tests do not prove that a real model is installed, available or produces acceptable plans.
- Live ComfyUI/GPU rendering is **not verified**. Mock adapter tests do not prove neural video generation or rendered visual quality.
- Scene quality checks operate on structured text plans. They do not inspect rendered frames or guarantee that generated video follows the plan.
- The complete Uvicorn + worker + live Ollama + live ComfyUI pipeline has not yet been run on target hardware.

## Inherited environment and security notes

- Android Termux Python 3.14 compatibility with the Pydantic native dependency remains a known installation limitation. Tests were run in the supplied Linux environment, not on the user's Android tablet.
- POLO v0.8 provides optional shared Bearer-token protection for `/api/v1/*`, but does not include user accounts or per-project authorization. Keep it bound to `127.0.0.1` unless the token is configured and the remaining network/security controls are addressed.
- POLO v0.8 retains the deterministic planning review improvements from v0.7 and adds optional API token protection; it does not train or fine-tune model weights. A compatible Ollama model, ComfyUI runtime, model files, custom nodes and capable hardware are still required for actual AI video generation.
- Python wheel packaging is checked separately during release verification.
