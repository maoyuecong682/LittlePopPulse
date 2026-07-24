"""Verify all ten LittlePopPulse source and execution artifacts."""

from __future__ import annotations

import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from compiler.trajectory_binary import verify_trajectory_binary


def main() -> None:
    source_dir = PROJECT_ROOT / "motions/labubu_10cm"
    compiled_dir = PROJECT_ROOT / "compiled/labubu_10cm"
    description = json.loads(
        (PROJECT_ROOT / "robot/labubu_10cm_description.json").read_text(
            encoding="utf-8"
        )
    )
    profile_hash = description["_build"]["urdf_sha256"]
    joint_order = list(description["active_joint_list"])
    sources = sorted(source_dir.glob("*.motion.json"))
    if len(sources) != 10:
        raise RuntimeError(f"Expected 10 motion sources, found {len(sources)}")

    for source in sources:
        motion_id = json.loads(source.read_text(encoding="utf-8"))["motion_id"]
        expected = {
            compiled_dir / f"{motion_id}.trajectory_model.json",
            compiled_dir / f"{motion_id}.trajectory.bin",
            compiled_dir / f"{motion_id}.trajectory_debug.json",
            compiled_dir / f"{motion_id}.compile_report.json",
        }
        missing = sorted(str(path) for path in expected if not path.is_file())
        if missing:
            raise RuntimeError(f"{motion_id} missing outputs: {missing}")
        report = json.loads(
            (compiled_dir / f"{motion_id}.compile_report.json").read_text(
                encoding="utf-8"
            )
        )
        if report["status"] != "success":
            raise RuntimeError(f"{motion_id} compile status is not success")
        binary = verify_trajectory_binary(
            compiled_dir / f"{motion_id}.trajectory.bin",
            robot_profile_hash=profile_hash,
            joint_order=joint_order,
        )
        if binary["sha256"] != report["trajectory_binary_sha256"]:
            raise RuntimeError(f"{motion_id} report hash does not match binary")
        print(
            f"OK  {motion_id:28} "
            f"{report['compiled_duration_us'] / 1_000_000:7.3f}s  "
            f"{report['sample_count']:6} samples"
        )
    print("VERIFIED 10/10 motions")


if __name__ == "__main__":
    main()
