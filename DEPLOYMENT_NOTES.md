# POLO v1.0.0 — Render deployment package

This package is based on the uploaded POLO_AI_v1_0_0_FINAL.zip and leaves that original release archive untouched.

## What is included

- Original POLO v1.0.0 application source and tests.
- `Dockerfile` for a Render web service.
- `render.yaml` blueprint.
- Runtime folders `data/` and `outputs/` are created empty.

## Important limitation

POLO v1.0.0 can use local Ollama for Deep Brain planning, but Ollama is a separate service. The Render blueprint therefore starts with:

`POLO_DEEP_BRAIN_ENABLED=false`

That means the deployed API can be brought online and connected to StoryForge using POLO's deterministic Quick Brain fallback, but this is NOT the full Ollama-backed Deep Brain.

To enable Deep Brain later, provide a reachable Ollama endpoint in `OLLAMA_URL` and set:

`POLO_DEEP_BRAIN_ENABLED=true`

Do not expose an unauthenticated Ollama server to the public internet.

## StoryForge connection

After deployment, StoryForge should use:

`POLO_URL=https://<your-polo-service>.onrender.com`

and the same secret as:

`POLO_API_KEY=<same value as POLO_API_TOKEN>`

The StoryForge adapter calls:

`POST /api/v1/plan`

with POLO v1.0.0's real PlanRequest fields.

## Verification

Health:
`GET /health`

Planning:
`POST /api/v1/plan`

The `/api/v1/*` routes require the configured Bearer token.
