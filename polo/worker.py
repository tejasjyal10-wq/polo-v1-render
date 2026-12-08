"""Durable plan-job worker. Run one worker process for a given SQLite database."""
from __future__ import annotations

import logging
import time

from .config import settings
from .memory import MemoryStore
from .service import build_planner
from .video.comfyui import ComfyUIEngine
from .pipeline import scene_prompt, scene_negative_prompt, assemble_video

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("polo.worker")


class PlanWorker:
    def __init__(self, database_path: str | None = None, video_engine=None):
        self.database_path = database_path or settings.database_path
        self.memory = MemoryStore(self.database_path)
        self.planner = build_planner(self.database_path)
        self.video_engine = video_engine or ComfyUIEngine(
            settings.comfyui_url,
            settings.comfyui_workflow,
            settings.video_output_dir,
            settings.video_job_timeout_seconds,
        )

    def recover(self) -> int:
        count = self.memory.recover_interrupted_jobs(settings.max_job_attempts)
        if count:
            log.warning("Recovered %s interrupted job(s).", count)
        return count

    def run_once(self) -> bool:
        job = self.memory.claim_next_job()
        if not job:
            return False
        try:
            if job["job_type"] == "plan":
                result = self.planner.plan(job["payload"])
                saved_result = {
                    "plan": result.plan,
                    "polo": {
                        "planner_mode": result.planner_mode,
                        "planner_provider": result.planner_provider,
                        "repair_attempts": result.repair_attempts,
                        "fallback_used": result.fallback_used,
                        "reviewers": result.reviewers,
                        "warnings": result.warnings,
                    },
                }
                log.info("Completed plan job %s (%s).", job["job_id"], result.planner_mode)
            elif job["job_type"] == "render_story":
                saved_result = self._run_story_render(job)
                log.info("Completed full story render job %s.", job["job_id"])
            elif job["job_type"] == "render_scene":
                payload = job["payload"]
                prompt_id = payload.get("comfyui_prompt_id")
                video = self._render_with_retries(
                    job["job_id"], payload, prompt_id,
                    prompt=payload.get("prompt"),
                    seed=int(payload.get("seed", 0)),
                    negative_prompt=payload.get("negative_prompt", ""),
                    bindings=self._render_bindings(payload, payload.get("scene_number", 1), payload.get("scene_count", 1)),
                )
                saved_result = {"video": video, "render_attempts": payload.get("render_attempts", 1)}
                log.info("Completed scene render job %s.", job["job_id"])
            else:
                raise ValueError(f"Unsupported job type: {job['job_type']}")
            self.memory.complete_job(job["job_id"], saved_result)
        except Exception as exc:
            self.memory.fail_job(job["job_id"], str(exc), settings.max_job_attempts)
            log.exception("Job %s failed.", job["job_id"])
        return True

    def _run_story_render(self, job: dict) -> dict:
        payload = job["payload"]
        request = payload.get("request", payload)
        plan_data = payload.get("plan")
        if plan_data is None:
            planned = self.planner.plan(request)
            plan_data = planned.plan
            payload["plan"] = plan_data
            payload["planner_metadata"] = {
                "planner_mode": planned.planner_mode,
                "planner_provider": planned.planner_provider,
                "repair_attempts": planned.repair_attempts,
                "fallback_used": planned.fallback_used,
                "reviewers": planned.reviewers,
                "warnings": planned.warnings,
            }
            payload["scene_results"] = []
            self.memory.update_job_payload(job["job_id"], payload)
        scene_results = payload.setdefault("scene_results", [])
        done = {int(item["scene_number"]): item for item in scene_results if item.get("status") == "completed"}
        scenes = plan_data.get("scenes", [])
        for scene_index, scene in enumerate(scenes):
            number = int(scene.get("scene_number", len(done) + 1))
            if number in done:
                continue
            previous_scene = scenes[scene_index - 1] if scene_index else None
            prompt = scene_prompt(plan_data, scene, previous_scene)
            negative = scene_negative_prompt(
                plan_data, scene,
                payload.get("negative_prompt", request.get("negative_prompt", "")),
            )
            bindings = self._render_bindings(
                {**request, "project_id": request.get("project_id", payload.get("project_id", "project")),
                 "visual_style": plan_data.get("visual_style", request.get("visual_style", "animated")),
                 "aspect_ratio": plan_data.get("aspect_ratio", request.get("aspect_ratio", "9:16"))},
                number, len(scenes), scene,
            )
            existing = next((item for item in scene_results if int(item.get("scene_number", -1)) == number), None)
            prompt_id = existing.get("comfyui_prompt_id") if existing else None
            if existing is None:
                existing = {"scene_number": number, "status": "queued", "attempts": 0}
                scene_results.append(existing)
            existing["status"] = "rendering"
            existing["motion_beats"] = 4
            payload["progress"] = {"stage": "rendering_scenes", "completed_scenes": len(done),
                                   "total_scenes": len(scenes), "current_scene": number}
            self.memory.update_job_payload(job["job_id"], payload)
            video = self._render_with_retries(
                job["job_id"], payload, prompt_id, prompt,
                int(request.get("seed", payload.get("seed", 0))) + number,
                existing, negative_prompt=negative, bindings=bindings,
            )
            prompt_id = payload.get("comfyui_prompt_id", prompt_id)
            result = {"scene_number": number, "status": "completed", "comfyui_prompt_id": prompt_id,
                      "attempts": payload.get("render_attempts", 1), "video": video}
            for idx, item in enumerate(scene_results):
                if int(item.get("scene_number", -1)) == number:
                    scene_results[idx] = result
                    break
            else:
                scene_results.append(result)
            done[number] = result
            self.memory.update_job_payload(job["job_id"], payload)
        files = []
        for item in sorted(scene_results, key=lambda entry: int(entry.get("scene_number", 0))):
            files.extend(item.get("video", {}).get("files", []))
        title_slug = "".join(ch.lower() if ch.isalnum() else "_" for ch in str(plan_data.get("title", "story"))).strip("_")[:60] or "story"
        # Persist the assembly stage before doing disk/FFmpeg work. If the worker
        # stops here, recovery can re-run assembly without submitting scenes again.
        payload["progress"] = {
            "stage": "assembling",
            "completed_scenes": len(scenes),
            "total_scenes": len(scenes),
        }
        self.memory.update_job_payload(job["job_id"], payload)

        assembly = assemble_video(files, f"{settings.video_output_dir}/{job['job_id']}_{title_slug}.mp4")
        if assembly.get("assembled") is not True:
            reason = assembly.get("reason") or "unknown_assembly_error"
            raise RuntimeError(f"Final video assembly failed: {reason}")

        payload["progress"] = {
            "stage": "completed",
            "completed_scenes": len(scenes),
            "total_scenes": len(scenes),
        }
        self.memory.update_job_payload(job["job_id"], payload)
        return {"plan": plan_data, "planner_metadata": payload.get("planner_metadata", {}), "scene_results": scene_results,
                "scene_files": files, "assembly": assembly, "progress": payload["progress"]}

    @staticmethod
    def _render_bindings(
        request: dict, scene_number: int, scene_count: int, scene: dict | None = None
    ) -> dict:
        """Values that model-specific ComfyUI workflows may optionally consume."""
        scene = scene or {}
        return {
            "PROJECT_ID": str(request.get("project_id", "project")),
            "SCENE_NUMBER": int(scene_number),
            "SCENE_COUNT": int(scene_count),
            "DURATION_SECONDS": int(scene.get("duration_seconds", request.get("duration_seconds", request.get("seconds_per_scene", 8)))),
            "ASPECT_RATIO": str(request.get("aspect_ratio", "9:16")),
            "VISUAL_STYLE": str(request.get("visual_style", "Roblox-inspired 3D animation")),
            "LOCATION": str(scene.get("location", "")),
            "CHARACTER_IDS": ",".join(str(value) for value in scene.get("character_ids", [])),
            "KEY_PROPS": ",".join(str(value) for value in scene.get("key_props", [])),
        }

    def _render_with_retries(self, job_id: str, payload: dict, prompt_id: str | None = None,
                             prompt: str | None = None, seed: int = 0, scene_entry: dict | None = None,
                             negative_prompt: str | None = None, bindings: dict | None = None) -> dict:
        """Retry transient render failures with bounded exponential backoff and durable attempt state."""
        max_attempts = max(1, settings.render_retry_attempts)
        last_error = None
        for attempt in range(1, max_attempts + 1):
            try:
                if not prompt_id:
                    if prompt is None:
                        prompt = payload["prompt"]
                    prompt_id = self.video_engine.submit_workflow(
                        prompt, payload.get("negative_prompt", "") if negative_prompt is None else negative_prompt,
                        seed, bindings=bindings,
                    )
                payload["active_prompt_id"] = prompt_id
                payload["comfyui_prompt_id"] = prompt_id
                payload["render_attempts"] = attempt
                if scene_entry is not None:
                    scene_entry["comfyui_prompt_id"] = prompt_id
                    scene_entry["attempts"] = attempt
                self.memory.update_job_payload(job_id, payload)
                result = self.video_engine.wait_for_video(prompt_id)
                payload.pop("active_prompt_id", None)
                payload.pop("last_render_error", None)
                if scene_entry is not None:
                    scene_entry.pop("last_error", None)
                self.memory.update_job_payload(job_id, payload)
                return result
            except Exception as exc:
                last_error = exc
                payload["render_attempts"] = attempt
                payload["last_render_error"] = str(exc)[:1000]
                if scene_entry is not None:
                    scene_entry["attempts"] = attempt
                    scene_entry["last_error"] = str(exc)[:1000]
                payload.pop("active_prompt_id", None)
                # The failed external task is no longer resumable. Clear its ID so a job-level
                # retry after worker recovery submits a fresh workflow instead of polling a
                # task that has already reported an error.
                payload.pop("comfyui_prompt_id", None)
                if scene_entry is not None:
                    scene_entry.pop("comfyui_prompt_id", None)
                self.memory.update_job_payload(job_id, payload)
                if attempt >= max_attempts:
                    break
                prompt_id = None
                delay = min(max(0.0, settings.render_retry_base_seconds) * (2 ** (attempt - 1)), 30)
                log.warning("Render attempt %s/%s failed for %s; retrying in %ss: %s",
                            attempt, max_attempts, job_id, delay, str(exc)[:300])
                time.sleep(delay)
        raise RuntimeError(f"Render failed after {max_attempts} attempts: {last_error}") from last_error


    def run_forever(self) -> None:
        self.recover()
        log.info("POLO v0.8 worker started; database=%s", self.database_path)
        while True:
            if not self.run_once():
                time.sleep(settings.worker_poll_seconds)


def main() -> None:
    PlanWorker().run_forever()


if __name__ == "__main__":
    main()
