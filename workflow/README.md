# ComfyUI workflows directory

This directory is intentionally shipped without `video_api_workflow.json`.
The original POLO v1.0.0 release does not bundle a ComfyUI workflow: a working
workflow depends on the ComfyUI version, installed video model, custom nodes,
and hardware available to the separate ComfyUI service.

To enable actual video rendering:

1. Set up a compatible ComfyUI instance with the video model and custom nodes
   required by the workflow you choose.
2. Export that workflow in ComfyUI **API format** (not the ordinary UI workflow
   format).
3. Place the exported JSON file here as `video_api_workflow.json`, or set
   `COMFYUI_WORKFLOW` to the correct path.
4. Configure `COMFYUI_URL` to the reachable ComfyUI API endpoint.
5. Check `GET /api/v1/video/diagnostics` and confirm both ComfyUI connectivity
   and `workflow_exists: true` before submitting render jobs.

POLO can replace these string placeholders in a compatible workflow:

- `{{PROMPT}}`, `{{NEGATIVE_PROMPT}}`, `{{SEED}}`
- `{{PROJECT_ID}}`, `{{SCENE_NUMBER}}`, `{{SCENE_COUNT}}`,
  `{{DURATION_SECONDS}}`
- `{{ASPECT_RATIO}}`, `{{VISUAL_STYLE}}`, `{{LOCATION}}`,
  `{{CHARACTER_IDS}}`, `{{KEY_PROPS}}`

Use only placeholders that match your workflow. Unresolved uppercase
`{{TOKEN}}` placeholders cause preflight validation to fail. A generic or
invented workflow is not included because it could refer to nodes or models
that are not installed on your ComfyUI instance.
