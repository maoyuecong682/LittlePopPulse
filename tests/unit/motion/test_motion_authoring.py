"""Tests for the Blender-independent Motion Authoring core."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from motion.authoring_session import AuthoringSession, AuthoringSessionError
from motion.motion_io import MotionIOError, load_motion, project_to_document, save_motion
from motion.motion_model import HoldSegment, RepeatSegment, TransitionSegment
from motion.motion_validator import MotionAuthoringValidationError, validate_motion_project
from motion.robot_pose_adapter import JointPositionLimit


class FakeRobot:
    def __init__(self, *, robot_id="labubu_10cm", profile_hash="hash-a") -> None:
        self.robot_id = robot_id
        self.profile_hash = profile_hash
        self.order = ["joint_yaw", "joint_arm"]
        self.values = {"joint_yaw": 0.0, "joint_arm": 0.0}
        self.limits = {
            "joint_yaw": JointPositionLimit(-1.0, 1.0),
            "joint_arm": JointPositionLimit(0.0, 1.5),
        }
        self.ready = True
        self.applied = []

    def is_ready(self): return self.ready
    def get_current_joint_positions(self): return dict(self.values)
    def get_joint_order(self): return list(self.order)
    def get_joint_limits(self): return dict(self.limits)
    def get_robot_id(self): return self.robot_id
    def get_robot_profile_hash(self): return self.profile_hash

    def set_joint_positions(self, values):
        if set(values) != set(self.order):
            raise ValueError("incomplete")
        self.values = dict(values)
        self.applied.append(dict(values))


class MotionAuthoringTest(unittest.TestCase):
    def setUp(self) -> None:
        self.robot = FakeRobot()
        self.session = AuthoringSession(self.robot)
        self.project = self.session.new_motion("cute_wave")

    def capture(self, name: str, yaw: float, arm: float, stop=False):
        self.robot.values = {"joint_yaw": yaw, "joint_arm": arm}
        return self.session.capture_pose(name, stop)

    def valid_project(self):
        idle = self.capture("idle", 0.0, 0.0, True)
        raised = self.capture("raised", 0.2, 0.8)
        self.session.add_segment(TransitionSegment(idle.pose_id, raised.pose_id, 600_000))
        self.session.add_segment(HoldSegment(raised.pose_id, 200_000))
        self.session.add_segment(RepeatSegment(raised.pose_id, idle.pose_id, 3, 100_000))
        return self.project

    def test_create_empty_project(self) -> None:
        self.assertEqual(self.project.motion_id, "cute_wave")
        self.assertEqual(self.project.poses, [])
        self.assertEqual(self.project.timeline, [])
        self.assertEqual(self.project.joint_order, self.robot.order)

    def test_capture_complete_pose_and_load_it_atomically(self) -> None:
        pose = self.capture("raised", 0.2, 0.8, True)
        self.assertEqual(pose.joints, self.robot.values)
        self.robot.values = {"joint_yaw": -0.1, "joint_arm": 0.1}
        self.session.load_pose(pose.pose_id)
        self.assertEqual(self.robot.applied, [pose.joints])

    def test_rejects_missing_joint_pose(self) -> None:
        self.robot.values = {"joint_yaw": 0.0}
        with self.assertRaisesRegex(MotionAuthoringValidationError, "exactly match"):
            self.session.capture_pose("bad", False)

    def test_rejects_out_of_limit_pose_without_clamping(self) -> None:
        self.robot.values["joint_arm"] = 2.0
        with self.assertRaisesRegex(MotionAuthoringValidationError, "outside"):
            self.session.capture_pose("bad", False)
        self.assertEqual(self.robot.values["joint_arm"], 2.0)

    def test_pose_update_delete_and_reorder(self) -> None:
        first = self.capture("first", 0.0, 0.0)
        second = self.capture("second", 0.1, 0.2)
        self.session.move_pose(second.pose_id, -1)
        self.assertEqual([pose.pose_id for pose in self.project.poses], ["second", "first"])
        self.robot.values = {"joint_yaw": 0.4, "joint_arm": 1.0}
        updated = self.session.update_pose(first.pose_id, stop=True)
        self.assertEqual(updated.pose_id, first.pose_id)
        self.assertEqual(updated.joints, self.robot.values)
        self.session.delete_pose(second.pose_id)
        self.assertEqual([pose.pose_id for pose in self.project.poses], ["first"])

    def test_add_transition_hold_repeat_and_calculate_duration(self) -> None:
        self.valid_project()
        self.assertIsInstance(self.project.timeline[0], TransitionSegment)
        self.assertIsInstance(self.project.timeline[1], HoldSegment)
        self.assertIsInstance(self.project.timeline[2], RepeatSegment)
        self.assertEqual(self.session.calculate_duration_us(), 1_400_000)
        self.assertEqual(self.session.validate(), 1_400_000)

    def test_segment_update_delete_and_reorder(self) -> None:
        self.valid_project()
        hold = self.project.timeline[1]
        updated = self.session.update_segment(
            hold.segment_id, HoldSegment("raised", 300_000)
        )
        self.assertEqual(updated.segment_id, hold.segment_id)
        self.session.move_segment(updated.segment_id, 1)
        self.assertEqual(self.project.timeline[2].segment_id, updated.segment_id)
        self.session.delete_segment(updated.segment_id)
        self.assertIsNone(self.project.segment_by_id(updated.segment_id))

    def test_rejects_segment_referencing_unknown_pose(self) -> None:
        self.capture("idle", 0.0, 0.0)
        with self.assertRaisesRegex(AuthoringSessionError, "missing"):
            self.session.add_segment(TransitionSegment("idle", "missing", 100))

    def test_validator_rejects_timeline_break(self) -> None:
        self.capture("a", 0.0, 0.0)
        self.capture("b", 0.1, 0.2)
        self.capture("c", 0.2, 0.4)
        self.session.add_segment(TransitionSegment("a", "b", 100))
        self.session.add_segment(HoldSegment("c", 100))
        with self.assertRaisesRegex(MotionAuthoringValidationError, "Timeline break"):
            self.session.validate()

    def test_save_and_load_round_trip(self) -> None:
        self.valid_project()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "cute_wave.motion.json"
            save_motion(self.project, path, self.robot)
            loaded = load_motion(path, self.robot)
            self.assertEqual(project_to_document(loaded), project_to_document(self.project))
            text = path.read_text(encoding="utf-8")
            self.assertTrue(text.endswith("\n"))
            self.assertEqual(json.loads(text)["schema_version"], "1.0")

    def test_robot_profile_mismatch_rejects_load_and_export(self) -> None:
        self.valid_project()
        other = FakeRobot(profile_hash="hash-b")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "motion.motion.json"
            save_motion(self.project, path, self.robot)
            with self.assertRaisesRegex(MotionIOError, "Profile hash"):
                load_motion(path, other)
            with self.assertRaisesRegex(MotionAuthoringValidationError, "Profile hash"):
                save_motion(self.project, Path(directory) / "bad.motion.json", other)

    def test_invalid_json_and_schema_are_rejected(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "bad.motion.json"
            path.write_text("{", encoding="utf-8")
            with self.assertRaisesRegex(MotionIOError, "Invalid Motion JSON"):
                load_motion(path, self.robot)
            path.write_text(json.dumps({"schema_version": "99"}), encoding="utf-8")
            with self.assertRaisesRegex(MotionIOError, "Unsupported schema_version"):
                load_motion(path, self.robot)

    def test_robot_not_ready_blocks_new_project(self) -> None:
        self.robot.ready = False
        with self.assertRaisesRegex(AuthoringSessionError, "not loaded or ready"):
            AuthoringSession(self.robot).new_motion("blocked")

    def test_delete_referenced_pose_is_rejected(self) -> None:
        self.valid_project()
        with self.assertRaisesRegex(AuthoringSessionError, "referenced"):
            self.session.delete_pose("idle")


if __name__ == "__main__":
    unittest.main()
