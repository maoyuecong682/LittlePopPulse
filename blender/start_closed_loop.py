"""Start the Labubu compiled-motion command/status loop in Blender."""

from __future__ import annotations

from pathlib import Path
import sys

import bpy


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from behavior.closed_loop import ClosedLoopNode
from controller.joint_controller import create_blender_controller


_NODE = None


def main() -> None:
    global _NODE
    controller = create_blender_controller(
        PROJECT_ROOT / "robot/labubu_10cm_description.json"
    )
    _NODE = ClosedLoopNode(
        controller,
        PROJECT_ROOT / "compiled/labubu_10cm",
    )
    _NODE.register_timer(bpy.app.timers.register)
    print(
        "LittlePopPulse closed loop ready: "
        "runtime/node_command.json -> runtime/node_status.json"
    )


if __name__ == "__main__":
    main()
