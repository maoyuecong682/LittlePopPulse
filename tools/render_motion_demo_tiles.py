"""Render normalized motion preview tiles inside Blender for the 2x5 GIF demo."""

from __future__ import annotations

import argparse
from bisect import bisect_left
from pathlib import Path
import sys
import tempfile

import bpy
from mathutils import Vector


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from compiler.motion_compiler import compile_motion
from compiler.motion_parser import load_robot_profile
from compiler.trajectory_binary import verify_trajectory_binary
from controller.joint_controller import create_blender_controller


MOTION_IDS = (
    "angry_protest",
    "annoyed_shaking_head",
    "curious_peek_around",
    "cute_shy_wave",
    "happy_bouncy_greeting",
    "sad_slump_and_sigh",
    "scared_recoil_and_tremble",
    "shy_hide_and_wave",
    "sleepy_doze",
    "surprised_pop",
)


def arguments() -> argparse.Namespace:
    values = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--frames", type=int, default=40)
    parser.add_argument("--fps", type=int, default=10)
    parser.add_argument("--size", type=int, default=300)
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument(
        "--real-time",
        action="store_true",
        help="Map every rendered second to one trajectory second and loop each motion independently",
    )
    parser.add_argument("--motions", nargs="*", choices=MOTION_IDS, default=list(MOTION_IDS))
    return parser.parse_args(values)


def nearest_sample(samples: list[dict], time_us: int) -> dict:
    times = [sample["time_us"] for sample in samples]
    index = bisect_left(times, time_us)
    if index == 0:
        return samples[0]
    if index == len(samples):
        return samples[-1]
    before, after = samples[index - 1], samples[index]
    return before if time_us - before["time_us"] <= after["time_us"] - time_us else after


def point_at(obj, target) -> None:
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def prepare_demo_stage(scene) -> None:
    camera_data = bpy.data.cameras.new("LPP_Demo_Camera")
    camera = bpy.data.objects.new("LPP_Demo_Camera", camera_data)
    scene.collection.objects.link(camera)
    camera.location = (0.28, 0.0, 0.012)
    camera_data.lens = 58
    point_at(camera, (0.0, 0.0, 0.0))
    scene.camera = camera

    key_data = bpy.data.lights.new("LPP_Demo_Key", "AREA")
    key_data.energy = 3
    key_data.shape = "DISK"
    key_data.size = 0.22
    key = bpy.data.objects.new("LPP_Demo_Key", key_data)
    scene.collection.objects.link(key)
    key.location = (0.24, -0.18, 0.25)
    point_at(key, (0.0, 0.0, 0.0))

    fill_data = bpy.data.lights.new("LPP_Demo_Fill", "AREA")
    fill_data.energy = 1
    fill_data.size = 0.18
    fill = bpy.data.objects.new("LPP_Demo_Fill", fill_data)
    scene.collection.objects.link(fill)
    fill.location = (0.18, 0.2, 0.08)
    point_at(fill, (0.0, 0.0, 0.0))

    scene.world.color = (0.035, 0.045, 0.065)
    scene.view_settings.look = "AgX - Medium High Contrast"


def main() -> None:
    args = arguments()
    args.output.mkdir(parents=True, exist_ok=True)
    description = PROJECT_ROOT / "robot/labubu_10cm_description.json"
    profile = load_robot_profile(description)
    controller = create_blender_controller(description)
    scene = bpy.context.scene
    prepare_demo_stage(scene)
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.eevee.taa_render_samples = args.samples
    scene.render.resolution_x = args.size
    scene.render.resolution_y = args.size
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.ffmpeg.ffmpeg_preset = "REALTIME"
    scene.render.fps = args.fps
    scene.render.fps_base = 1
    scene.frame_start = 0
    scene.frame_end = args.frames - 1

    with tempfile.TemporaryDirectory(prefix="lpp_demo_compile_") as temporary:
        for motion_id in args.motions:
            motion_path = PROJECT_ROOT / f"motions/labubu_10cm/{motion_id}.motion.json"
            output = Path(temporary) / motion_id
            result = compile_motion(description, motion_path, output, sample_rate_hz=1000)
            binary = verify_trajectory_binary(
                result["trajectory_binary_path"],
                robot_profile_hash=profile.profile_hash,
                joint_order=profile.joint_order,
            )
            header, samples = binary["header"], binary["samples"]

            def apply_motion(active_scene, _depsgraph=None):
                if args.real_time:
                    global_time_us = round(
                        active_scene.frame_current * 1_000_000 / args.fps
                    )
                    time_us = global_time_us % header["duration_us"]
                else:
                    progress = active_scene.frame_current / max(args.frames - 1, 1)
                    time_us = round(progress * header["duration_us"])
                sample = nearest_sample(samples, time_us)
                controller.set_joint_values(
                    {
                        name: sample["positions"][index] / header["position_scale"]
                        for index, name in enumerate(header["joint_order"])
                    }
                )

            bpy.app.handlers.frame_change_pre.append(apply_motion)
            try:
                scene.render.filepath = str(args.output / f"{motion_id}.mp4")
                scene.frame_set(0)
                bpy.ops.render.render(animation=True)
            finally:
                bpy.app.handlers.frame_change_pre.remove(apply_motion)
            print(f"Rendered demo tile: {motion_id}")


if __name__ == "__main__":
    main()
