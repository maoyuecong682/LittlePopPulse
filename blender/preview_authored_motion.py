"""Compile an authored motion and preview only its official integer samples."""

from __future__ import annotations

import argparse
from bisect import bisect_left
import math
from pathlib import Path
import sys
import tempfile

import bpy

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from compiler.motion_compiler import compile_motion
from compiler.motion_parser import load_robot_profile
from compiler.trajectory_binary import verify_trajectory_binary
from controller.joint_controller import create_blender_controller
from robot.project_config import project_path


_HANDLER_TAG = "compiled_integer_motion_preview_v1"
_runtime = None
_temporary = None


def _arguments() -> argparse.Namespace:
    arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("motion", type=Path)
    parser.add_argument("--description", type=Path, default=project_path("description"))
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--sample-rate", type=int, default=1000)
    parser.add_argument("--playback-rate", type=float, default=1.0)
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--autoplay", action="store_true")
    return parser.parse_args(arguments)


def _nearest_sample(samples, time_us: int):
    times = [sample["time_us"] for sample in samples]
    index = bisect_left(times, time_us)
    if index == 0:
        return samples[0]
    if index == len(samples):
        return samples[-1]
    before, after = samples[index - 1], samples[index]
    # Exact deterministic tie rule: choose the earlier official sample.
    return before if time_us - before["time_us"] <= after["time_us"] - time_us else after


def install(
    motion_path: Path,
    description_path: Path,
    fps: int,
    *,
    sample_rate_hz: int = 1000,
    playback_rate: float = 1.0,
    loop: bool = False,
) -> int:
    """Compile once, verify once, and install a nearest-integer-sample handler."""
    global _runtime, _temporary
    if fps <= 0:
        raise ValueError("Preview FPS must be positive")
    if not math.isfinite(playback_rate) or playback_rate <= 0.0:
        raise ValueError("Playback rate must be finite and positive")
    _temporary = tempfile.TemporaryDirectory(prefix="labubu_trajectory_preview_")
    result = compile_motion(
        description_path, motion_path, _temporary.name, sample_rate_hz=sample_rate_hz
    )
    profile = load_robot_profile(description_path)
    binary = verify_trajectory_binary(
        result["trajectory_binary_path"],
        robot_profile_hash=profile.profile_hash,
        joint_order=profile.joint_order,
    )
    controller = create_blender_controller(description_path)
    header, samples = binary["header"], binary["samples"]
    _runtime = (header, samples, controller, fps, playback_rate, loop)

    for handler in tuple(bpy.app.handlers.frame_change_post):
        if getattr(handler, _HANDLER_TAG, False):
            bpy.app.handlers.frame_change_post.remove(handler)

    def apply_preview(scene, _depsgraph=None) -> None:
        (
            active_header,
            active_samples,
            active_controller,
            preview_fps,
            active_playback_rate,
            should_loop,
        ) = _runtime
        time_us = round(
            (scene.frame_current - scene.frame_start)
            * 1_000_000
            * active_playback_rate
            / preview_fps
        )
        duration = active_header["duration_us"]
        time_us = time_us % duration if should_loop and duration else min(max(time_us, 0), duration)
        sample = _nearest_sample(active_samples, time_us)
        active_controller.set_joint_values(
            {
                name: sample["positions"][index] / active_header["position_scale"]
                for index, name in enumerate(active_header["joint_order"])
            }
        )

    setattr(apply_preview, _HANDLER_TAG, True)
    bpy.app.handlers.frame_change_post.append(apply_preview)
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = fps, 1.0
    scene.frame_start = 0
    scene.frame_end = math.ceil(
        header["duration_us"] * fps / (1_000_000 * playback_rate)
    )
    scene.frame_set(0)
    return scene.frame_end


def main() -> None:
    args = _arguments()
    final_frame = install(
        args.motion.resolve(),
        args.description.resolve(),
        args.fps,
        sample_rate_hz=args.sample_rate,
        playback_rate=args.playback_rate,
        loop=args.loop,
    )
    if args.autoplay and bpy.context.screen is not None:
        bpy.ops.screen.animation_play()
    print(
        f"Compiled integer preview ready: {args.motion} | frames 0-{final_frame} | "
        f"{args.fps} FPS | loop={args.loop}"
    )


if __name__ == "__main__":
    main()
