"""Command-line entry point for the standard Motion Compiler."""

from __future__ import annotations

import argparse
import json

from compiler.motion_compiler import compile_motion


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("robot_profile")
    parser.add_argument("motion")
    parser.add_argument("output_dir")
    parser.add_argument("--sample-rate", type=int, default=1000)
    args = parser.parse_args()
    print(json.dumps(
        compile_motion(
            args.robot_profile, args.motion, args.output_dir, args.sample_rate
        ),
        ensure_ascii=False,
        indent=2,
    ))


if __name__ == "__main__":
    main()
