# POLO AI 2.0 — Architecture & Delivery Plan

Status: development blueprint; no production behavior changed.

## Product direction
POLO is a general-purpose AI platform with story-to-video intelligence as a flagship capability. It should expose reusable, authenticated services to first-party applications such as StoryForge and PROJECT 2027.

## System boundaries
- POLO Core API: authentication, request validation, orchestration, rate limits, observability and versioned APIs.
- POLO Intelligence: model routing, conversation/task orchestration, reasoning workflows, tool selection and evaluation.
- POLO Memory: user-approved memories, project context, retrieval and explicit retention controls.
- POLO Sync: encrypted backup/restore, version history and device synchronization for connected apps. Sync must not depend on an AI model being available.
- POLO SLM: optional small-language-model inference for narrow, measurable tasks.
- POLO Studio services: story/scene planning, character/world continuity, quality review and video-provider orchestration.
- POLO Web App: dashboard, chat, settings, connected applications and service health.

## SLM strategy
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
1. Start with an existing compact instruct model through a separately configurable inference endpoint.
2. Benchmark latency, memory, cost and task accuracy on a fixed POLO evaluation set.
3. Use prompt/structured-output improvements before fine-tuning.
4. Only consider LoRA/QLoRA fine-tuning after collecting lawful, consented, quality-reviewed examples.
5. Consider training a model from scratch only if there is a clear capability gap, sufficient data and compute.

Do not assume a large SLM will run reliably inside the existing Render web service. Begin with a local or separately hosted inference provider; keep the API integration provider-neutral.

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
6. Add model routing and a measured SLM adapter.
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
