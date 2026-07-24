import json
from pathlib import Path
import unittest


class MimicDescriptionTests(unittest.TestCase):
    def test_description_preserves_joint_modes_and_mimic_parameters(self):
        description = json.loads(
            Path("robot/labubu_10cm_description.json").read_text(encoding="utf-8")
        )
        modes = {spec["control_mode"] for spec in description["joints"].values()}
        self.assertEqual(modes, {"active", "mimic", "fixed"})
        self.assertEqual(
            description["active_joint_list"],
            [
                name for name, spec in description["joints"].items()
                if spec["control_mode"] == "active"
            ],
        )
        for name, spec in description["joints"].items():
            for field in (
                "joint_name", "joint_type", "control_mode", "axis",
                "limit", "parent", "child",
            ):
                self.assertIn(field, spec, f"{name}.{field}")
            if spec["control_mode"] == "mimic":
                for field in ("mimic_source", "multiplier", "offset"):
                    self.assertIn(field, spec, f"{name}.{field}")


if __name__ == "__main__":
    unittest.main()
