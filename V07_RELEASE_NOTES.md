# POLO AI v0.7 — Scene Intelligence & Quality Control

## Integrated upgrades

1. Added `SceneQualityAuditor` as part of the existing planning review council.
2. Detects near-duplicate scene action beats using a conservative token-set similarity check.
3. Detects nearly identical visual prompts across scenes.
4. Flags actions that are too vague to communicate a concrete visible beat.
5. Returns structured finding codes and scene numbers to help the planner request targeted corrections.
6. Preserves the existing v0.6 World Bible, character memory, ComfyUI workflow adapter, job persistence, retry logic and FFmpeg assembly.

## Review behavior

The review council now returns four reports: Story Director, Continuity Guardian, Production Editor and Scene Quality Auditor. A plan with duplicated scene beats or overly vague action descriptions fails deterministic review and can enter the existing one-pass model repair flow.

## Verification boundary

The auditor inspects structured text plans only. It does not inspect rendered pixels, detect visual defects in generated MP4s, guarantee character identity in actual frames, or improve model weights. Live Ollama inference and live ComfyUI/GPU rendering remain deferred until the agreed full integration-test phase.
