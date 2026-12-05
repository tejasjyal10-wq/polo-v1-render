# POLO AI v0.8 — API Protection & Safe Deployment

## Integrated upgrades

1. Added optional shared Bearer-token authentication for every `/api/v1/*` endpoint.
2. Protected story planning, queued jobs, job status, character library, project memory and runtime diagnostics with the same configured token.
3. Used constant-time comparison for supplied and configured tokens.
4. Returned HTTP 401 with `WWW-Authenticate: Bearer` for missing or invalid credentials.
5. Kept `/health` public for process and deployment health probes.
6. Preserved backward compatibility when `POLO_API_TOKEN` is unset for trusted localhost-only development.
7. Added configuration and request-header guidance to `.env.example` and README.

## Security boundary

This is shared API-token protection, not user authentication, identity management, rate limiting or per-project authorization. Anyone holding the shared token has access to all versioned API routes. Configure a long random secret before exposing the API beyond localhost, keep Ollama and ComfyUI on trusted networks, and do not treat this feature as a complete public multi-user security model.

## Verification boundary

Automated tests verify protected-route denial, valid-token access, health-check availability and backward-compatible behavior when authentication is not configured. They do not constitute a penetration test or validate deployment/network configuration. Live Ollama inference and ComfyUI/GPU rendering remain hardware-dependent and unverified unless separately tested on the target machine.
