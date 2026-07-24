import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from controller.joint_controller import JointController, MimicJointControlError


class RecordingInterface:
    def __init__(self):
        self.calls = []

    def set_joint_values(self, values, joints):
        self.calls.append((dict(values), dict(joints)))


class MimicJointControllerTests(unittest.TestCase):
    def setUp(self):
        source = Path("robot/labubu_10cm_description.json")
        self.description = json.loads(source.read_text(encoding="utf-8"))
        self.temporary = TemporaryDirectory()
        path = Path(self.temporary.name) / "description.json"
        path.write_text(json.dumps(self.description), encoding="utf-8")
        self.interface = RecordingInterface()
        self.controller = JointController(self.interface, path)

    def tearDown(self):
        self.temporary.cleanup()

    def test_only_active_joints_are_exposed_to_ui_and_action_layers(self):
        self.assertEqual(
            list(self.controller.joints),
            self.description["active_joint_list"],
        )
        self.assertTrue(
            all(spec["control_mode"] == "active" for spec in self.controller.joints.values())
        )

    def test_direct_mimic_command_is_rejected(self):
        mimic = next(
            name for name, spec in self.controller.all_joints.items()
            if spec["control_mode"] == "mimic"
        )
        with self.assertRaisesRegex(
            MimicJointControlError,
            "This joint is a mimic joint and cannot be controlled directly",
        ):
            self.controller.set_joint_value(mimic, 0.1)

    def test_master_command_expands_all_mimic_targets(self):
        for slave, spec in self.controller.all_joints.items():
            if spec["control_mode"] != "mimic":
                continue
            master = spec["mimic_source"]
            limits = self.controller.joints[master]["limits"]
            target = limits["lower"] + 0.25 * (limits["upper"] - limits["lower"])
            self.controller.set_joint_value(master, target)
            sent = self.interface.calls[-1][0]
            self.assertAlmostEqual(
                sent[slave],
                spec["multiplier"] * target + spec["offset"],
            )


if __name__ == "__main__":
    unittest.main()
