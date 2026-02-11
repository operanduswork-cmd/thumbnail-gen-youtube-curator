"""
Structured JSON logging for every orchestrator run.

Creates one log file per invocation in knowledge_base/logs/.
Tracks per-step timing, success/fail, error details, quality checks, and API calls.
"""

import os
import json
import time
import traceback
import uuid
from datetime import datetime, timezone


def create_logs_directory(knowledge_base_path: str) -> str:
    """Ensure knowledge_base/logs/ exists, return path."""
    logs_dir = os.path.join(knowledge_base_path, "logs")
    os.makedirs(logs_dir, exist_ok=True)
    return logs_dir


def get_traceback_string() -> str:
    """Capture current exception traceback as string."""
    return traceback.format_exc()


class RunLogger:
    """Manages structured logging for a single orchestrator run."""

    def __init__(self, knowledge_base_path: str):
        self._logs_dir = create_logs_directory(knowledge_base_path)
        self._run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:8]
        self._log_path = os.path.join(self._logs_dir, f"run_{self._run_id}.json")
        self._log = {
            "run_id": self._run_id,
            "timestamp_start": None,
            "timestamp_end": None,
            "duration_seconds": None,
            "transcript_preview": None,
            "transcript_length": None,
            "steps": [],
            "summary": {},
            "final_result_keys": [],
        }
        self._steps = {}  # step_id -> index in self._log["steps"]
        self._step_counter = 0

    def start_run(self, transcript_preview: str) -> None:
        """Record run start time and input summary."""
        self._log["timestamp_start"] = datetime.now(timezone.utc).isoformat()
        self._log["transcript_preview"] = transcript_preview[:200]
        self._log["transcript_length"] = len(transcript_preview)
        self._run_start = time.monotonic()

    def start_step(self, step_name: str, inputs_summary: dict = None) -> str:
        """Record step start, return step_id for tracking."""
        self._step_counter += 1
        step_id = f"step_{self._step_counter:03d}"

        step_record = {
            "step_id": step_id,
            "step_name": step_name,
            "timestamp_start": datetime.now(timezone.utc).isoformat(),
            "timestamp_end": None,
            "duration_seconds": None,
            "success": None,
            "inputs_summary": inputs_summary or {},
            "outputs_summary": None,
            "api_calls": [],
            "quality_checks": {},
            "error": None,
        }

        self._log["steps"].append(step_record)
        self._steps[step_id] = len(self._log["steps"]) - 1
        # Store start time for duration calc
        step_record["_start_mono"] = time.monotonic()

        return step_id

    def end_step(
        self,
        step_id: str,
        success: bool,
        outputs_summary: dict = None,
        error_details: dict = None,
        quality_results: dict = None,
    ) -> None:
        """Record step completion with timing, outputs, errors, quality."""
        idx = self._steps.get(step_id)
        if idx is None:
            return

        step = self._log["steps"][idx]
        step["timestamp_end"] = datetime.now(timezone.utc).isoformat()
        step["duration_seconds"] = round(time.monotonic() - step.pop("_start_mono", time.monotonic()), 3)
        step["success"] = success
        step["outputs_summary"] = outputs_summary
        step["error"] = error_details
        step["quality_checks"] = quality_results or {}

    def log_api_call(
        self,
        step_id: str,
        model: str,
        latency_ms: float,
        status_code: int = None,
    ) -> None:
        """Record an API call within a step."""
        idx = self._steps.get(step_id)
        if idx is None:
            return

        self._log["steps"][idx]["api_calls"].append({
            "model": model,
            "latency_ms": round(latency_ms, 1),
            "status_code": status_code,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    def log_retry(self, step_id: str, attempt: int, delay: float, error_msg: str) -> None:
        """Record a retry attempt within a step."""
        idx = self._steps.get(step_id)
        if idx is None:
            return

        if "retries" not in self._log["steps"][idx]:
            self._log["steps"][idx]["retries"] = []

        self._log["steps"][idx]["retries"].append({
            "attempt": attempt,
            "delay_seconds": round(delay, 2),
            "error": error_msg,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

    def end_run(self, final_result: dict = None) -> str:
        """Finalize run, write log to disk, return log file path."""
        self._log["timestamp_end"] = datetime.now(timezone.utc).isoformat()
        self._log["duration_seconds"] = round(time.monotonic() - self._run_start, 3)

        # Clean up any leftover mono times
        for step in self._log["steps"]:
            step.pop("_start_mono", None)

        # Build summary
        steps = self._log["steps"]
        succeeded = sum(1 for s in steps if s["success"] is True)
        failed = sum(1 for s in steps if s["success"] is False)
        total_api = sum(len(s.get("api_calls", [])) for s in steps)
        total_api_latency = sum(
            c["latency_ms"] for s in steps for c in s.get("api_calls", [])
        )

        self._log["summary"] = {
            "total_steps": len(steps),
            "steps_succeeded": succeeded,
            "steps_failed": failed,
            "total_api_calls": total_api,
            "total_api_latency_ms": round(total_api_latency, 1),
        }

        if final_result:
            self._log["final_result_keys"] = list(final_result.keys())

        # Write to disk
        try:
            with open(self._log_path, "w", encoding="utf-8") as f:
                json.dump(self._log, f, indent=2, ensure_ascii=False)
        except Exception:
            pass  # Don't let logging failures break the pipeline

        return self._log_path

    def get_log_path(self) -> str:
        return self._log_path
