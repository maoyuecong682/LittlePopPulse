"""Blender integration check for active-only UI and mimic pose expansion."""

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import bpy

from blender import motion_editor_ui
from controller.joint_controller import create_blender_controller


description_path = PROJECT_ROOT / "robot/labubu_10cm_description.json"
controller = create_blender_controller(description_path)
motion_editor_ui.register(controller, None)

assert motion_editor_ui._joint_names == controller.active_joint_list
assert all(
    controller.all_joints[name]["control_mode"] == "active"
    for name in motion_editor_ui._joint_names
)

for slave, spec in controller.all_joints.items():
    if spec["control_mode"] != "mimic":
        continue
    master = spec["mimic_source"]
    limits = controller.joints[master]["limits"]
    target = limits["lower"] + 0.25 * (limits["upper"] - limits["lower"])
    controller.set_joint_value(master, target)
    obj = bpy.data.objects[spec["blender_object"]]
    expected = spec["multiplier"] * target + spec["offset"]
    assert abs(float(obj["joint_target"]) - expected) < 1e-9

print("Mimic Blender/UI integration: OK")
