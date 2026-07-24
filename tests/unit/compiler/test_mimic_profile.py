import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from compiler.compiler_model import MotionCompileError
from compiler.motion_parser import load_motion_source, load_robot_profile


class MimicProfileTests(unittest.TestCase):
    def test_profile_and_motion_surface_only_active_joints(self):
        description_path = Path("robot/labubu_10cm_description.json")
        description = json.loads(description_path.read_text(encoding="utf-8"))
        profile = load_robot_profile(description_path)
        self.assertEqual(list(profile.joint_order), description["active_joint_list"])

        motion = Path("motions/labubu_10cm/angry_protest.motion.json")
        project, _, _ = load_motion_source(motion, profile)
        self.assertEqual(project.joint_order, description["active_joint_list"])

    def test_motion_with_mimic_command_is_rejected(self):
        description_path = Path("robot/labubu_10cm_description.json")
        profile = load_robot_profile(description_path)
        source = json.loads(
            Path("motions/labubu_10cm/angry_protest.motion.json").read_text(encoding="utf-8")
        )
        invalid = copy.deepcopy(source)
        mimic = next(
            name for name, spec in json.loads(
                description_path.read_text(encoding="utf-8")
            )["joints"].items()
            if spec["control_mode"] == "mimic"
        )
        invalid["joint_order"].append(mimic)
        next(iter(invalid["poses"].values()))["joints"][mimic] = 0.0
        with TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.motion.json"
            path.write_text(json.dumps(invalid), encoding="utf-8")
            with self.assertRaises(MotionCompileError):
                load_motion_source(path, profile)


if __name__ == "__main__":
    unittest.main()
