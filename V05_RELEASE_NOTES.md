# POLO AI v0.5 — Motion & Continuity Upgrade

## What's new

1. **Motion-beat prompting:** each scene prompt now has an establish → action → reaction → settle arc. This encourages visible action instead of static posing; it is prompt engineering, not a claim that a vision model has inspected the generated clip.
2. **Scene-to-scene transition bridges:** later scenes receive context from the previous scene, including location/action and any explicit transition. Prompts request motivated camera/movement bridges and preservation of character, outfit, prop and motion continuity.
3. **Bounded render retries:** transient ComfyUI submission/polling failures receive a configurable number of attempts with capped exponential backoff. External task IDs and attempt counts are saved to SQLite so worker restarts can resume the latest task.
4. **Per-scene progress:** full-story job payloads expose stage, completed scene count, total scenes and current scene through the existing job status endpoint.
5. **More resilient assembly:** POLO tries stream-copy concatenation first, then a normalized H.264/AAC re-encode if stream-copy fails. It now refuses to assemble when any requested scene clip is missing, records missing paths in the manifest, and removes stale output from an earlier run.
6. **Reliable submission retries:** single-scene and full-story jobs retry temporary ComfyUI submission failures as well as render/poll failures.
7. **Backward-compatible API:** existing planning, character memory, render-scene and render-story endpoints remain in place.
8. **Local-only security boundary:** documentation now warns that the API has no authentication or per-project authorization and must not be exposed to a LAN or the public internet as-is.

## Configuration

- `POLO_RENDER_RETRY_ATTEMPTS=3` includes the initial attempt.
- `POLO_RENDER_RETRY_BASE_SECONDS=1` sets the first retry delay; subsequent delays double and are capped at 30 seconds.

## Verification boundary

See `BUILD_VERIFICATION.md` for the current test results. The suite includes local mock HTTP servers and an FFmpeg test that concatenates generated sample clips. It does not verify live Ollama inference, a real ComfyUI workflow, GPU rendering, visual quality from generated scenes or performance on a particular machine. Synthetic FFmpeg tests cover mixed audio/silent clip ordering and audio/video duration alignment; clips from an actual ComfyUI workflow still need target-machine testing. A compatible ComfyUI workflow and local hardware are required for real video output.


## Post-release reliability repair

- Scene input and output paths are resolved to absolute paths before the FFmpeg concat manifest is written, preventing project-relative paths from being reinterpreted relative to the manifest directory.
- FFprobe inspects each scene and validates the final assembled file's video stream and expected duration. A non-empty but invalid, truncated or audio-incomplete output is not accepted as success.
- Mixed audio/silent scenes are normalized to matching H.264/AAC streams. Silent segments receive a stereo silence track, and audio padding is capped to the probed video duration to prevent duration drift.
- Full-story jobs persist an `assembling` progress stage and become `completed` only after assembly succeeds. If assembly fails, the error is recorded and the job can retry assembly while reusing its completed scene renders.
- The `/health` route now runs a database query and returns HTTP 503 with `database: unavailable` when SQLite cannot be queried, instead of always reporting `ready`.
- Regression coverage now verifies both assembly failure and success, restart/resume behavior, both mixed-audio orderings, video-only output, relative paths and database-health failure.
