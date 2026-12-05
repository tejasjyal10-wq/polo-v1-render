# POLO AI v0.6 — World Continuity & Workflow Adaptation

## Integrated upgrades

1. Added a typed `WorldBible` shared by the complete story: setting, palette, lighting, atmosphere and recurring elements.
2. Added optional per-scene `environment_details`, `key_props` and `lighting`; the Deep Brain prompt and rule-based review now check for the new scene/world context.
3. Improved deterministic Quick Brain fallback so it creates the same world-level continuity structure rather than returning scene-only prompts.
4. Expanded positive scene prompts with the World Bible, environment design, key props, lighting, canonical character details and scene-to-scene prop/position continuity.
5. Added `scene_negative_prompt()` to combine stable anti-drift constraints with user-provided negative prompts without duplicate entries.
6. Added optional ComfyUI workflow bindings for project ID, scene number/count, duration, aspect ratio, visual style, location, character IDs and key props. Existing prompt/negative-prompt/seed placeholders remain compatible.
7. Added preflight errors for malformed workflow roots and unresolved placeholders, and deduplicated repeated output artifacts.
8. Added `GET /api/v1/video/diagnostics` for ComfyUI availability and configured workflow-file checks.
9. Added defaults for the new `PlanRequest` and `VideoSceneRequest` fields so older request bodies remain valid.

## New workflow placeholders

- Core: `{{PROMPT}}`, `{{NEGATIVE_PROMPT}}`, `{{SEED}}`
- Scene metadata: `{{PROJECT_ID}}`, `{{SCENE_NUMBER}}`, `{{SCENE_COUNT}}`, `{{DURATION_SECONDS}}`
- Visual metadata: `{{ASPECT_RATIO}}`, `{{VISUAL_STYLE}}`, `{{LOCATION}}`, `{{CHARACTER_IDS}}`, `{{KEY_PROPS}}`

Only use placeholders required by the selected ComfyUI workflow. POLO rejects unresolved uppercase placeholders before submitting the workflow.

## Verification boundary

The v0.6 automated tests exercise request contracts, story planning validation, world/scene continuity prompt construction, negative-prompt composition, workflow binding and preflight, mocked ComfyUI interaction, job persistence/retry, and FFmpeg clip assembly. They do not establish that a given video model follows prompts correctly, preserve visual identity in real output, or run successfully on every GPU/device. Live Ollama and ComfyUI inference remain deferred until the complete version's integration-test phase, as agreed.

## Model boundary

This release improves how POLO plans stories and prepares model-specific workflows. It does not fine-tune, retrain or change the weights of an Ollama or ComfyUI model. Video generation still depends on the external model/workflow that the user configures.
