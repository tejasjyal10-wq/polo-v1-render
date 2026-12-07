# POLO AI 2.0 — Architecture & Delivery Plan

Status: development blueprint; no production behavior changed.

## Product direction
POLO is a general-purpose AI platform with story-to-video intelligence as a flagship capability. It should expose reusable, authenticated services to first-party applications such as StoryForge and PROJECT 2027.

## System boundaries
- POLO Core API: authentication, request validation, orchestration, rate limits, observability and versioned APIs.
- POLO Intelligence: model routing, conversation/task orchestration, reasoning workflows, tool selection and evaluation.
- POLO Memory: user-approved memories, project context, retrieval and explicit retention controls.
- POLO Sync: encrypted backup/restore, version history and device synchronization for connected apps. Sync must not depend on an AI model being available.
- POLO KIRA: POLO’s named small-language-model module for narrow, measurable tasks. KIRA is exposed through the same POLO API and deployed with the POLO web service.
- POLO Studio services: story/scene planning, character/world continuity, quality review and video-provider orchestration.
- POLO Web App: dashboard, chat, settings, connected applications and service health.

## KIRA / SLM strategy
KIRA is POLO’s small-language-model module. The first integration uses the Qwen2.5-1.5B-Instruct model through the Hugging Face Inference Providers OpenAI-compatible API. The KIRA adapter, routes, configuration and diagnostics live inside the same POLO application and Render web service; model inference is performed by the configured hosted provider, not by a second Render service. Keep the provider and model configurable so the backend can be changed after evaluation.

Use a hybrid model architecture rather than asking a small model to do every task.

### Good initial SLM tasks
- Intent and request classification.
- Routing suggestions and task categorization.
- Structured extraction into validated JSON schemas.
- Tagging and organizing user-approved memories.
- Lightweight moderation/format checks and simple transformations.

### Keep with stronger models initially
- Complex reasoning and multi-step planning.
- Long-form story development and nuanced creative writing.
- Difficult code generation and debugging.
- High-impact decisions or tasks where a weak result could cause harm.

### Integration design
- Define a provider-neutral ModelProvider interface.
- Add a model router with task-specific policies, timeouts, retries and fallbacks.
- Make SLM use opt-in per task until evaluation proves it reliable.
- Validate all structured outputs against schemas; never trust model output as executable instructions.
- Log model/provider/version and evaluation metadata without unnecessarily retaining private prompts.
- Keep model inference separate from the Sync/database path.

### Model development path
1. Start with KIRA using an existing compact instruct model through a configurable hosted inference endpoint.
2. Benchmark latency, memory, cost and task accuracy on a fixed POLO evaluation set.
3. Use prompt/structured-output improvements before fine-tuning.
4. Only consider LoRA/QLoRA fine-tuning after collecting lawful, consented, quality-reviewed examples.
5. Consider training a model from scratch only if there is a clear capability gap, sufficient data and compute.

Do not load model weights into the Render web process by default. Keep KIRA integrated into the single POLO deployment while calling a hosted inference provider over HTTPS; this avoids needing a second Render service or exceeding the web service memory budget.

## Data and reliability principles
- Replace temporary /tmp persistence for production data with a durable managed database/storage service.
- Backups need encryption in transit and at rest, ownership checks, restore validation and retention limits.
- Keep secrets in environment variables/secret management, never in the repository.
- Separate user accounts and project namespaces; enforce authorization on every read/write.
- Add migrations, health checks, structured logs and automated tests.
- Keep local app storage as a fallback for PROJECT 2027.
- Never make backup/restore dependent on the availability of the language model.

## Delivery sequence
1. Audit current v1 code, tests, deployment configuration and API contracts.
2. Stabilize persistence, configuration, security and test coverage.
3. Add versioned core interfaces and provider abstraction.
4. Implement POLO Sync and test backup/restore independently.
5. Build POLO web dashboard and icon assets.
6. Add model routing and evaluate KIRA against a fixed set of lightweight tasks.
7. Connect PROJECT 2027 through authenticated Sync APIs.
8. Upgrade StoryForge to consume POLO Intelligence/Memory APIs.
9. Add multimodal capabilities incrementally with explicit evaluation gates.

## Acceptance gates
- Existing v1 story-planning tests remain green.
- A database restart/redeploy does not erase durable project data.
- Backup can be exported, restored and integrity-checked.
- Cross-user access tests prove tenant isolation.
- SLM routing has measurable quality/latency thresholds and a reliable fallback.
- StoryForge can operate its editing workspace when POLO inference is unavailable.


## KIRA API (first integration)
- `GET /api/v1/kira/diagnostics`: reports whether KIRA credentials and model configuration are present.
- `POST /api/v1/kira/chat`: sends a short request to KIRA and returns its response.
- Environment: `KIRA_API_KEY` (or `HF_TOKEN`), `KIRA_API_BASE_URL`, `KIRA_MODEL`, and `KIRA_TIMEOUT_SECONDS`.
- The API key is a server-side secret and must never be placed in browser code or committed to Git.
- Hosted inference availability, usage limits and any charges depend on the provider account. Do not assume requests are free; verify the account's current allowance before enabling live inference.
