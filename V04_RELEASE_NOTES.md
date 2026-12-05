# POLO AI v0.4.0 Release Notes

## New end-to-end job
Use `POST /api/v1/jobs/render-story` to queue the complete flow. The worker plans the story once, renders scenes sequentially, and persists each render status and external ComfyUI task ID. On restart it reuses saved task IDs and skips scene entries already completed.

## Prompt continuity
The worker builds a render prompt per scene that includes story title/style/aspect, location, action, camera movement, visual description, continuity notes, canon for referenced characters and global continuity rules.

## Assembly
POLO uses ffmpeg concat copy mode when available. The result includes `assembly.assembled`, `assembly.output` or a failure reason. If concat cannot complete, individual downloaded scenes are retained and a manifest is written. Install/configure ffmpeg separately.

## API
- `POST /api/v1/jobs/render-story` — queue whole-story production
- `GET /api/v1/jobs/{job_id}` — poll state/result

## Test status
The included tests are automated with fakes/mocks. They do not prove live Ollama inference, a valid user ComfyUI workflow, hardware performance, or real clip concatenation. Run `python -m pytest` in your environment and complete a real render before treating video generation as production verified.
