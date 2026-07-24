"""Verified playback of canonical integer trajectory binaries."""

from __future__ import annotations

from bisect import bisect_left
import math
from pathlib import Path
import re
import time
from typing import Callable

from compiler.trajectory_binary import verify_trajectory_binary


MOTION_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


class MotionPlaybackError(ValueError):
    """Raised when a motion command or trajectory is unsafe to execute."""


class MotionPlayer:
    """Apply official integer samples according to a monotonic clock."""

    def __init__(
        self,
        joint_controller,
        motion_dir: Path,
        status_callback: Callable[[dict], object],
        *,
        clock: Callable[[], float] = time.monotonic,
        status_interval: float = 0.1,
    ) -> None:
        self.joint_controller = joint_controller
        self.motion_dir = Path(motion_dir).resolve()
        self.status_callback = status_callback
        self.clock = clock
        self.status_interval = float(status_interval)
        self._active: dict | None = None

    @property
    def active(self) -> bool:
        return self._active is not None

    def _identity(self) -> tuple[str, list[str]]:
        description = self.joint_controller.description
        profile_hash = description.get("_build", {}).get("urdf_sha256")
        joint_order = list(description.get("active_joint_list", ()))
        if not isinstance(profile_hash, str) or not joint_order:
            raise MotionPlaybackError("Joint controller has an incomplete Robot Description")
        return profile_hash, joint_order

    def prepare(self, motion_id: object, loop: object, playback_rate: object) -> dict:
        if not isinstance(motion_id, str) or not MOTION_ID_PATTERN.fullmatch(motion_id):
            raise MotionPlaybackError("motion_id must contain only letters, digits, _ or -")
        if not isinstance(loop, bool):
            raise MotionPlaybackError("loop must be boolean")
        if (
            isinstance(playback_rate, bool)
            or not isinstance(playback_rate, (int, float))
            or not math.isfinite(float(playback_rate))
            or float(playback_rate) <= 0.0
            or float(playback_rate) > 1.0
        ):
            raise MotionPlaybackError("playback_rate must be within (0, 1] for limit safety")
        path = (self.motion_dir / f"{motion_id}.trajectory.bin").resolve()
        if path.parent != self.motion_dir:
            raise MotionPlaybackError("motion path escapes the configured directory")
        if not path.is_file():
            raise MotionPlaybackError(f"Compiled motion not found: {motion_id}")
        profile_hash, joint_order = self._identity()
        trajectory = verify_trajectory_binary(
            path,
            robot_profile_hash=profile_hash,
            joint_order=joint_order,
        )
        return {
            "motion_id": motion_id,
            "loop": loop,
            "playback_rate": float(playback_rate),
            "trajectory": trajectory,
            "sample_times": [sample["time_us"] for sample in trajectory["samples"]],
        }

    @staticmethod
    def _nearest_sample(samples: list[dict], times: list[int], time_us: int) -> dict:
        index = bisect_left(times, time_us)
        if index == 0:
            return samples[0]
        if index == len(samples):
            return samples[-1]
        before, after = samples[index - 1], samples[index]
        return before if time_us - before["time_us"] <= after["time_us"] - time_us else after

    def _apply_sample(self, active: dict, time_us: int) -> None:
        trajectory = active["trajectory"]
        header = trajectory["header"]
        sample = self._nearest_sample(
            trajectory["samples"],
            active["sample_times"],
            time_us,
        )
        scale = float(header["position_scale"])
        values = {
            name: sample["positions"][index] / scale
            for index, name in enumerate(header["joint_order"])
        }
        self.joint_controller.apply_validated_values(values)

    def _status(self, active: dict, status: str, **extra) -> dict:
        duration_us = int(active["trajectory"]["header"]["duration_us"])
        return {
            "command_id": active["command_id"],
            "type": "motion.play",
            "status": status,
            "motion_id": active["motion_id"],
            "loop": active["loop"],
            "playback_rate": active["playback_rate"],
            "duration_us": duration_us,
            **extra,
        }

    def start(self, prepared: dict, command_id: str) -> None:
        if self._active is not None:
            replaced = self._active
            self.status_callback(
                self._status(replaced, "stopped", reason="preempted", replaced_by=command_id)
            )
        now = self.clock()
        active = {
            **prepared,
            "command_id": command_id,
            "started_at": now,
            "last_status_at": now,
            "cycle": 0,
        }
        self._active = active
        self._apply_sample(active, 0)
        self.status_callback(self._status(active, "accepted", progress=0.0, elapsed_us=0))
        self.status_callback(self._status(active, "running", progress=0.0, elapsed_us=0))

    def stop(self, command_id: str) -> None:
        stopped = self._active
        self._active = None
        self.status_callback(
            {
                "command_id": command_id,
                "type": "motion.stop",
                "status": "completed",
                "stopped_command_id": stopped["command_id"] if stopped else None,
                "motion_id": stopped["motion_id"] if stopped else None,
            }
        )

    def fail_active(self, error: Exception) -> None:
        active = self._active
        self._active = None
        if active is not None:
            self.status_callback(self._status(active, "failed", error=str(error)))

    def tick(self) -> bool:
        active = self._active
        if active is None:
            return False
        try:
            now = self.clock()
            raw_elapsed_us = max(
                0,
                round((now - active["started_at"]) * active["playback_rate"] * 1_000_000),
            )
            duration_us = int(active["trajectory"]["header"]["duration_us"])
            if active["loop"] and duration_us:
                cycle, time_us = divmod(raw_elapsed_us, duration_us)
                active["cycle"] = cycle
            else:
                time_us = min(raw_elapsed_us, duration_us)
            self._apply_sample(active, time_us)
            if not active["loop"] and raw_elapsed_us >= duration_us:
                self._active = None
                self.status_callback(
                    self._status(
                        active,
                        "completed",
                        progress=1.0,
                        elapsed_us=duration_us,
                    )
                )
                return True
            if now - active["last_status_at"] >= self.status_interval:
                active["last_status_at"] = now
                self.status_callback(
                    self._status(
                        active,
                        "running",
                        progress=(time_us / duration_us if duration_us else 1.0),
                        elapsed_us=time_us,
                        cycle=active["cycle"],
                    )
                )
            return True
        except Exception as error:
            self.fail_active(error)
            return False
