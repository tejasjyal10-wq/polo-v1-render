# POLO AI v1.0.0.0

**Local-first story intelligence with persistent character continuity, collaborative review, repair and a durable job queue.**

POLO v1.0.0 is a self-contained development package. It does not call a paid text-generation API. The primary planner talks to a locally running Ollama server. If the local model is unavailable, POLO can produce a clearly labelled deterministic Quick Brain fallback storyboard; it never pretends that this fallback came from a neural model.

## What changed in v0.8

- Added optional shared Bearer-token authentication for every `/api/v1/*` endpoint, including planning, jobs, character memory and runtime diagnostics.
- Uses constant-time token comparison and returns a standard `401` response with `WWW-Authenticate` when credentials are missing or invalid.
- Keeps `/health` public for process monitoring.
- Authentication is opt-in for backward-compatible trusted localhost development; configure a long random `POLO_API_TOKEN` before exposing the API beyond localhost.
- This is shared API-token protection, not user accounts or per-project authorization. Keep the API and ComfyUI on trusted networks.

## What changed in v0.7

- Added a deterministic Scene Quality Auditor to the existing review council.
- Detects near-duplicate scene actions and near-identical visual prompts before a plan is accepted.
- Flags action descriptions that are too vague to communicate a concrete visible beat.
- Adds structured finding codes and affected scene numbers for targeted repair prompts.
- Preserves the v0.6 World Bible, continuity data, model adapters, durable worker and FFmpeg pipeline.

These are conservative planning-time checks, not computer-vision inspection of rendered frames. They do not train or fine-tune model weights.

## What changed in v0.6

1. **Shared World Bible:** plans now include a common setting, visual palette, lighting language, atmosphere and recurring world elements.
2. **Scene environment continuity:** every planned scene can carry environment details, lighting and key props, which are included in the render prompt alongside canonical character cards.
3. **Continuity-aware negative prompts:** POLO adds reusable anti-drift constraints for character redesign, outfit changes, prop teleportation, lighting flicker, static posing and other common inconsistencies, while preserving user-supplied negative prompts.
4. **Model/workflow-ready bindings:** ComfyUI workflows can consume scene number/count, duration, aspect ratio, style, location, character IDs and key props through optional placeholders. The core prompt, negative prompt and seed placeholders remain supported.
5. **Workflow preflight:** non-object workflow files and unresolved POLO placeholders are rejected before a render is submitted. Duplicate output artifacts are filtered before download.
6. **Video runtime diagnostics:** `GET /api/v1/video/diagnostics` reports ComfyUI connectivity and whether the configured workflow file exists.
7. **Backward-compatible request fields:** new scene metadata and prompt controls have defaults, so existing plan and render requests can still be used.

These are software, planning and workflow-integration improvements. v0.6 does not train model weights or bundle a video model. Actual model inference and visual consistency must still be validated against the selected Ollama/ComfyUI models and workflows on the target machine.

## What changed in v0.5

1. **Motion-beat prompts:** every scene receives an establish → action → reaction → settle structure to encourage visible movement rather than static posing.
2. **Continuity transitions:** each scene prompt can use the previous scene's location, action and transition, with instructions to preserve character identity, outfits, props and motion direction.
3. **Bounded render retries:** ComfyUI failures retry with capped exponential backoff; task IDs and attempt counts are persisted for restart recovery. Configure with `POLO_RENDER_RETRY_ATTEMPTS` and `POLO_RENDER_RETRY_BASE_SECONDS`.
4. **Scene progress:** full-story jobs expose stage, completed/total scene counts and current scene in the persisted job payload.
5. **Robust assembly:** FFprobe validates every input and the final output's video stream and duration. FFmpeg stream-copy is attempted first; mixed audio/silent scenes are normalized to matching H.264/AAC streams with duration-bounded silence inserted for silent scenes.
6. **Truthful story completion:** a full-story job enters `assembling` before FFmpeg runs and is marked `completed` only after a valid final video is confirmed. Failed assembly is recorded and retried without rendering already-completed scenes again.

## What changed in v0.4

1. **End-to-end story render jobs:** `POST /api/v1/jobs/render-story` queues one job that plans a story, saves the plan and progress, renders scenes sequentially through ComfyUI, persists each scene result and resumes polling saved ComfyUI task IDs after worker restart.
2. **Continuity-aware render prompts:** each render prompt includes scene action, location, visual prompt, camera movement, character canon and global continuity rules.
3. **Clip assembly:** when `ffmpeg` and `ffprobe` are installed, POLO attempts a local concat assembly. It saves an assembly manifest and preserves individual clips if assembly fails; the full-story job is not falsely marked complete.

## What changed in v0.3

1. **Deep Brain first:** the local model is the primary story planner. It receives the story request, saved character canon and project notes, and returns schema-constrained JSON.
2. **Quick Brain safety net:** a deterministic fallback keeps basic planning available when the local model is offline or returns an unusable plan. The API reports `planner_mode` and `fallback_used` so the user can distinguish the two.
3. **Three-role review council:** Story Director checks story structure, Continuity Guardian checks character IDs and canon rules, and Production Editor checks scene timing, action and visual prompt completeness.
4. **One repair pass:** when the first Deep Brain plan fails review, POLO asks the local model once to repair the issues, then validates it again.
5. **Persistent character library:** SQLite stores appearance, outfit, voice and personality. Existing character identity fields are locked unless an explicit update is requested.
6. **Project memory:** save continuity notes and retrieve them with character canon for later story planning.
7. **Restart-safe planning jobs:** the API stores jobs in SQLite; a separate worker claims and processes them. The job status and result remain available after the API is restarted.
8. **Persistent render jobs:** single-scene render requests use the same durable queue and worker as story planning; a long render does not block the browser request.
9. **Self-hosted video adapter:** `polo/video/comfyui.py` can submit a ComfyUI API workflow and download the produced video file. This is an adapter, not a bundled video model or a preconfigured LTX workflow.

## POLO as a production story planner (v1.1)

POLO can use KIRA as its primary cloud planner through `POLO_PLANNER_PROVIDER=kira`. The KIRA planner is deliberately chunked:

1. One bounded response creates the story summary, character/world bible and short scene outline.
2. Each scene is generated in its own bounded response using the shared bible and neighboring scene context.
3. If one response is truncated or invalid, POLO retries only that segment.
4. The completed structured plan is checked by the existing Pydantic schema and review council before it is saved or returned.

Configure these Render environment variables:

- `POLO_DEEP_BRAIN_ENABLED=true`
- `POLO_PLANNER_PROVIDER=kira`
- `KIRA_API_KEY` (or `HF_TOKEN`) as a private secret
- `KIRA_PLAN_BLUEPRINT_TOKENS=800`
- `KIRA_PLAN_SCENE_TOKENS=700`

The KIRA output limits are capped at 800 tokens per request. This prevents a single whole-story completion from hitting a large-output cutoff; it does **not** remove Hugging Face/provider quotas, model availability limits or hosting costs. The plan endpoint is synchronous; a long multi-scene plan can take longer than a single chat request.

`GET /api/v1/diagnostics` now reports the selected planner provider, whether the planner is ready, and whether KIRA has a configured key. A response with `selected_planner_provider=quick_fallback` means AI planning is not currently connected and POLO used its labelled deterministic fallback.

For StoryForge integration, set `POLO_API_BASE_URL` and `POLO_API_TOKEN` in the StoryForge service. The token must exactly match POLO's `POLO_API_TOKEN`. Never commit either secret into GitHub or put it in browser-side code.

## Requirements

- Python 3.11 or newer.
- Ollama for local Deep Brain inference.
- A model installed in Ollama. The default is `qwen3.5:4b`; you can select another local chat model using `POLO_MODEL`.
- For video rendering only: a separately installed ComfyUI instance, an API-format workflow with the required model/custom nodes, and hardware capable of running that workflow.
- For final story-video assembly: FFmpeg **and** FFprobe must be installed and available on `PATH`.

The default POLO model tag is `qwen3.5:4b`. Verify that this exact tag is available in your Ollama installation, or set `POLO_MODEL` to the exact tag you installed. Memory requirements depend on the selected model, quantization, context length and other running processes.

## Install

From the project directory:

```bash
python -m venv .venv
```

Activate it:

```bash
# Linux / macOS
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1
```

Install POLO and its test tools:

```bash
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Create your environment file:

```bash
cp .env.example .env
```

On Windows, copy `.env.example` to `.env` using File Explorer if `cp` is unavailable. Edit `.env` only when changing model, paths or ports.

## Start the local model

Install and start Ollama separately, then install the default model:

```bash
ollama pull qwen3.5:4b
```

The model is downloaded to the machine running Ollama. POLO does not pull large models automatically. To use a different model, change `POLO_MODEL` in `.env` to the exact installed Ollama model tag.

## Run POLO

Open two terminals in the project directory. Activate the same virtual environment in each.

**Terminal 1 — API server:**

```bash
uvicorn polo.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — persistent job worker:**

```bash
python -m polo.worker
```

The API and worker must use the same `POLO_DATABASE_PATH`. Run one worker process for a given SQLite database. The API can accept jobs while the worker is offline; those jobs remain queued until the worker starts.

**Local security boundary:** POLO v0.6 does not include user authentication or per-project access control. Keep the API bound to `127.0.0.1` and use it only on a trusted local machine. Do not expose it directly to a LAN, public IP, reverse proxy or internet until authentication and authorization are added. The ComfyUI endpoint should also remain on a trusted local network.

### API token protection (v0.8)

For trusted localhost-only development, `POLO_API_TOKEN` may remain blank. Before allowing requests from another device or network, set a long random secret in `.env`:

```env
POLO_API_TOKEN=replace-with-a-long-random-secret
```

Send this header on every `/api/v1/*` request:

```http
Authorization: Bearer replace-with-a-long-random-secret
```

Missing or incorrect tokens receive HTTP 401. `/health` remains public for health checks. This shared-token mechanism does not identify individual users or enforce per-project permissions.

Health check: <http://127.0.0.1:8000/health>
Diagnostics: <http://127.0.0.1:8000/api/v1/diagnostics>
Video runtime diagnostics: <http://127.0.0.1:8000/api/v1/video/diagnostics>
Interactive API docs: <http://127.0.0.1:8000/docs>

## API examples

### Plan immediately

`POST /api/v1/plan`

```json
{
  "project_id": "demo-story",
  "prompt": "A young explorer discovers a hidden city beneath a floating island and must restore its power.",
  "scene_count": 5,
  "seconds_per_scene": 8,
  "visual_style": "Roblox-inspired cinematic 3D animation",
  "aspect_ratio": "9:16",
  "negative_prompt": "no character redesign, no outfit changes",
  "seed": 1234
}
```

The response contains `plan` plus a `polo` report with planner mode, whether fallback was used, repair count, and four reviewer results, including the Scene Quality Auditor. The plan now includes `world_bible`; each scene may include `environment_details`, `lighting` and `key_props`.

### Queue a plan

`POST /api/v1/jobs/plan` with the same JSON body returns a `job_id` and `queued` status. The worker processes it. Poll:

`GET /api/v1/jobs/{job_id}`

A completed job contains the plan under `job.result.plan`.

### Queue an entire story-to-video job (v0.4 through v0.8)

`POST /api/v1/jobs/render-story` accepts the same `PlanRequest` body as `/api/v1/jobs/plan`. POLO stores the request, then the worker plans the story, renders each scene in order, stores progress and ComfyUI task IDs after each submission, and assembles local clips with `ffmpeg`. Poll `GET /api/v1/jobs/{job_id}`. The result contains `plan`, `scene_results`, `scene_files`, and a verified `assembly` report. The persisted progress stage moves through `rendering_scenes`, `assembling` and `completed`. If assembly fails, the job remains retryable (up to the configured job-attempt limit), the reason is recorded, and completed scene renders are reused on the next attempt rather than submitted again. Missing scene files can never produce a successful full-story job.

Mixed audio/silent scenes are normalized to matching H.264/AAC stream layouts. Silent scenes receive duration-matched silence so later audio remains in sync. POLO validates the assembled output with FFprobe before reporting success. This is sequential orchestration, not a guarantee of a single final video: a working ComfyUI workflow and compatible hardware are still required.

### Queue a single-scene video render

`POST /api/v1/jobs/render-scene`

```json
{
  "project_id": "demo-story",
  "prompt": "Roblox-inspired 3D animation: a hero sprints across a moving sky bridge, dodges swinging signs and reaches the checkpoint.",
  "negative_prompt": "static pose, character redesign, blurry motion",
  "seed": 42,
  "scene_number": 2,
  "scene_count": 5,
  "duration_seconds": 8,
  "visual_style": "Roblox-inspired 3D animation",
  "aspect_ratio": "9:16"
}
```

The API saves the request and returns a job ID. The worker submits the prompt to the configured ComfyUI workflow, stores the returned ComfyUI prompt ID in SQLite, and downloads the actual output file. If the worker restarts after that ID has been saved, it resumes polling the same ComfyUI task rather than submitting a new render. Poll `GET /api/v1/jobs/{job_id}`; the completed render is available in `job.result.video.files`. The file path is on the machine running the POLO worker.

### Character memory

- `GET /api/v1/projects/{project_id}/characters`
- `POST /api/v1/projects/{project_id}/characters`
- `GET /api/v1/projects/{project_id}/memory`
- `POST /api/v1/projects/{project_id}/memory/notes`

To make an intentional canon change, pass `allow_identity_update: true` with the character update. Without that explicit flag, POLO returns HTTP 409 when an existing character's identity details are changed.

## Video Intelligence V1

POLO exposes `POST /api/v1/video/inspect` for uploaded MP4, WebM, MOV or MKV renders (maximum 100 MB). The first inspector version uses FFprobe for stream metadata and FFmpeg's `blackdetect` and `freezedetect` filters to flag likely blank intervals and prolonged frozen frames. The temporary upload is deleted after inspection.

This is a **technical quality check**, not full visual understanding. It cannot yet verify whether characters perform the intended actions, whether a phone is picked up or dropped correctly, whether a vehicle interaction is coherent, or whether expressions match the story. The response explicitly sets `semantic_analysis_available: false` so StoryForge does not mistake technical checks for semantic approval. A vision-capable temporal-analysis adapter is the next milestone.

Install FFmpeg and FFprobe on the POLO host for frame-level technical checks. If FFmpeg is missing but FFprobe is installed, metadata inspection still works and the response reports that black/freeze scans were skipped.

## ComfyUI video adapter

The adapter runs a submitted scene prompt through a ComfyUI workflow exported in API format. The workflow file can contain string placeholders where you want POLO to insert values:

- Core: `{{PROMPT}}`, `{{NEGATIVE_PROMPT}}`, `{{SEED}}`
- Scene context: `{{PROJECT_ID}}`, `{{SCENE_NUMBER}}`, `{{SCENE_COUNT}}`, `{{DURATION_SECONDS}}`
- Visual context: `{{ASPECT_RATIO}}`, `{{VISUAL_STYLE}}`, `{{LOCATION}}`, `{{CHARACTER_IDS}}`, `{{KEY_PROPS}}`

The extra bindings are optional; use only the ones your chosen workflow needs. An unresolved uppercase `{{TOKEN}}` causes a preflight error before submission, so add a binding or remove the placeholder. `PROMPT`, `NEGATIVE_PROMPT` and `SEED` are reserved and always come from the POLO render request.

Set `COMFYUI_URL`, `COMFYUI_WORKFLOW` and `POLO_VIDEO_OUTPUT_DIR` in `.env`. Call `ComfyUIEngine.submit_scene(prompt, negative_prompt, seed)` from Python. POLO submits to `/prompt`, checks `/history/{prompt_id}`, and downloads video entries (`videos`, `gifs`, or video extensions returned in an `images` list) from `/view`.

A valid ComfyUI workflow is not bundled because model workflows depend on the installed ComfyUI version, model files and custom nodes. POLO can orchestrate every planned scene, but this test package does not verify GPU inference or visual output quality. Check `/api/v1/video/diagnostics` for ComfyUI connectivity and the configured workflow path. Live model execution and visual quality require separate integration and hardware tests.

## Tests

```bash
python -m pytest
python -m compileall -q polo
bash scripts/smoke_test.sh
```

The automated suite tests the planner, World Bible review, repeated-scene/action quality checks, fallback/recovery, character memory locks, queue persistence/concurrency, API contracts and SQLite health checks, the Ollama and ComfyUI HTTP adapters, workflow bindings/preflight, scene retries and resumability, continuity prompts and negative-prompt composition, and FFmpeg assembly using generated sample clips. Assembly tests cover mixed audio/silent clips in both orders, all-silent clips, relative paths, missing files, output validation and re-encode fallback. Live inference and GPU rendering still require the target machine's Ollama and ComfyUI services. See `BUILD_VERIFICATION.md` for the exact verification boundary.

## Troubleshooting

- **`ollama_available: false`:** start Ollama and check `OLLAMA_URL`.
- **`configured_model_installed: false`:** pull the configured model or change `POLO_MODEL` to an installed model tag.
- **Jobs stay queued:** the API does not run the worker inside the web process. Start `python -m polo.worker` in a second terminal.
- **A story stays queued after rendering scenes:** inspect `job.error` and the assembly manifest. The worker retries assembly up to `POLO_MAX_JOB_ATTEMPTS`; it reuses saved scene results and does not mark a story complete until FFprobe confirms the final output.
- **A job remains queued after restart:** start the worker; it recovers interrupted `running` jobs on startup.
- **Character update returns 409:** the identity is locked. Set `allow_identity_update: true` only when the change is intentional.
- **Video workflow timeout:** check ComfyUI itself, the API-format workflow, required nodes/models, and the ComfyUI console logs.

## Scope and limitations

POLO v1.1 orchestrates chunked KIRA-backed story planning (or optional local Ollama inference), World Bible continuity, scene-aware prompt construction, model-ready ComfyUI workflow bindings, retryable renders and optional clip assembly. KIRA uses a configured external OpenAI-compatible inference provider and model; it is not a trained foundation model and it does not train model weights. ComfyUI supplies the optional video execution runtime. Provider availability, usage quotas and pricing, model licences, disk space and inference time still apply.

## Where the AI runs

The Android/tablet browser is only a client. The POLO API, worker and Ollama model must run on a computer or server that can keep those processes running; the video workflow additionally needs hardware compatible with the ComfyUI model. If the local model endpoint cannot be reached, POLO reports that condition and uses the labelled Quick Brain fallback. Hosting the API on a lightweight web service does not automatically provide the GPU or memory required for local model/video inference.
