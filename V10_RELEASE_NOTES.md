# POLO AI v1.0.0 — Final Software Intelligence Release

This release is the final verified software foundation after v0.9. It preserves the v0.8/v0.9 architecture and adds explicit specialist-agent contracts, persistent Story State, and project-scoped context retrieval.

## Added
- 12 validated specialist-agent contracts.
- Persistent Story State derived only from approved StoryPlans.
- Lightweight project-scoped context retrieval.
- Story State and context API endpoints.
- Planner persistence of Story State.
- Regression coverage for agent orchestration and Story State.

## Verification boundary
This release does not claim that POLO has a separately trained language or video model. It also does not claim real GPU/video-model inference was performed in this packaging environment. The ComfyUI and FFmpeg integrations remain real, model/provider dependent components.

## Release acceptance
The release is accepted only after the included test suite, compilation, extraction, and smoke checks pass.
