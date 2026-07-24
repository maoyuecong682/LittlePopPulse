"""Independent acceptance tests for the deterministic Motion Compiler."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from compiler.canonical_evaluator import evaluate_coefficients, evaluate_trajectory
from compiler.compiler_model import MotionCompileError
from compiler.motion_compiler import compile_motion
from compiler.motion_parser import load_motion_source, load_robot_profile
from compiler.node_classifier import classify_nodes
from compiler.quantization import (
    quantize_position_rad,
    round_half_to_even,
)
from compiler.timeline_expander import expand_timeline
from compiler.time_scaler import scale_durations
from compiler.derivative_estimator import estimate_node_derivatives
from compiler.quintic_hermite import build_segments
from compiler.trajectory_binary import read_trajectory_binary, verify_trajectory_binary
from compiler.trajectory_sampler import sample_trajectory
from compiler.trajectory_validator import validate_c2, validate_segments


ROOT = Path(__file__).resolve().parents[3]
PROFILE = ROOT / "robot/labubu_10cm_description.json"
MOTION = ROOT / "motions/labubu_10cm/happy_bouncy_greeting.motion.json"


class MotionCompilerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = load_robot_profile(PROFILE)
        cls.project, _, cls.source_hash = load_motion_source(MOTION, cls.profile)

    def nodes_and_model(self):
        nodes = expand_timeline(self.project)
        classify_nodes(nodes, self.profile.joint_order)
        estimate_node_derivatives(nodes, self.profile.joint_order)
        model = {
            "joint_order": list(self.profile.joint_order),
            "duration_us": nodes[-1].absolute_time_us,
            "segments": build_segments(nodes, self.profile.joint_order),
        }
        return nodes, model

    def test_stop_pass_reverse_repeat_and_hold(self):
        nodes, _ = self.nodes_and_model()
        self.assertTrue(all(v == 0 for v in nodes[0].velocities.values()))
        pass_nodes = [
            (n, j) for n in nodes for j, kind in n.classifications.items()
            if kind == "pass_through"
        ]
        self.assertTrue(
            all(n.velocities[j] != 0 for n, j in pass_nodes),
            "Every classified pass-through node must have non-zero velocity",
        )
        reverse = [
            (n, j) for n in nodes for j, kind in n.classifications.items()
            if kind == "reverse"
        ]
        self.assertTrue(reverse)
        self.assertTrue(all(n.velocities[j] == 0 for n, j in reverse))
        repeat_nodes = [n for n in nodes if str(n.source["kind"]).startswith("repeat")]
        self.assertEqual(len(repeat_nodes), 4)
        hold_pairs = [
            (a, b) for a, b in zip(nodes, nodes[1:])
            if b.source["kind"] == "hold"
        ]
        self.assertTrue(hold_pairs)
        for a, b in hold_pairs:
            self.assertEqual(a.positions, b.positions)
            self.assertTrue(all(x == 0 for x in a.velocities.values()))
            self.assertTrue(all(x == 0 for x in b.velocities.values()))

    def test_c2_unique_analytic_evaluation(self):
        _, model = self.nodes_and_model()
        validate_c2(model)
        for left, right in zip(model["segments"], model["segments"][1:]):
            for name in model["joint_order"]:
                a = evaluate_coefficients(left["coefficients"][name], 1.0, left["duration_us"])
                b = evaluate_coefficients(right["coefficients"][name], 0.0, right["duration_us"])
                for derivative in ("position", "velocity", "acceleration"):
                    self.assertAlmostEqual(a[derivative], b[derivative], places=9)
        self.assertEqual(evaluate_trajectory(model, 123456), evaluate_trajectory(model, 123456))
        with self.assertRaises(MotionCompileError):
            evaluate_trajectory(model, 1.5)

    def test_dense_validator_detects_interior_overshoot(self):
        _, model = self.nodes_and_model()
        broken = copy.deepcopy(model)
        broken["segments"][0]["coefficients"]["joint_eye_left"] = [0, 10, 0, 0, 0, -10]
        violations = validate_segments(broken, self.profile, samples_per_segment=200)
        self.assertTrue(any(v["type"].startswith("position") for v in violations))

    def test_integer_index_sampling_and_float_coefficients(self):
        _, model = self.nodes_and_model()
        step, samples = sample_trajectory(model, 500)
        self.assertEqual(step, 2000)
        self.assertEqual(
            [x["time_us"] for x in samples[:-1]],
            [i * step for i in range(len(samples) - 1)],
        )
        self.assertTrue(
            all(isinstance(c, float) for s in model["segments"]
                for cs in s["coefficients"].values() for c in cs)
        )

    def test_round_half_even_sign_and_overflow(self):
        self.assertEqual(round_half_to_even(2.5), 2)
        self.assertEqual(round_half_to_even(3.5), 4)
        self.assertEqual(round_half_to_even(-2.5), -2)
        self.assertEqual(round_half_to_even(-3.5), -4)
        self.assertEqual(quantize_position_rad(0.0000025), 2)
        with self.assertRaises(MotionCompileError):
            quantize_position_rad(3000.0)

    def test_each_derivative_limit_triggers_order_aware_time_scaling(self):
        base = [1_000_000]
        for kind, actual, expected_minimum in (
            ("velocity", 2.0, 2_000_000),
            ("acceleration", 4.0, 2_000_000),
            ("jerk", 8.0, 2_000_000),
        ):
            scaled = scale_durations(
                base,
                [{
                    "segment_index": 0,
                    "type": kind,
                    "actual": actual,
                    "limit": 1.0,
                }],
            )
            self.assertGreater(scaled[0], expected_minimum)

    def test_compile_binary_roundtrip_hash_and_time_scaling(self):
        with TemporaryDirectory() as first, TemporaryDirectory() as second:
            one = compile_motion(PROFILE, MOTION, first, 500)
            two = compile_motion(PROFILE, MOTION, second, 500)
            self.assertEqual(one["sha256"], two["sha256"])
            self.assertGreater(
                one["compile_report"]["compiled_duration_us"],
                one["compile_report"]["original_duration_us"],
            )
            read = read_trajectory_binary(one["trajectory_binary_path"])
            verified = verify_trajectory_binary(
                one["trajectory_binary_path"],
                robot_profile_hash=self.profile.profile_hash,
                joint_order=self.profile.joint_order,
            )
            self.assertEqual(read["samples"], verified["samples"])
            data = bytearray(Path(one["trajectory_binary_path"]).read_bytes())
            data[-40] ^= 1
            damaged = Path(first) / "damaged.bin"
            damaged.write_bytes(data)
            with self.assertRaises(MotionCompileError):
                verify_trajectory_binary(damaged)

    def test_pose_change_changes_hash(self):
        with TemporaryDirectory() as directory:
            source = json.loads(MOTION.read_text(encoding="utf-8"))
            changed = copy.deepcopy(source)
            changed["poses"]["happy_left"]["joints"]["joint_yaw"] += 0.001
            changed_path = Path(directory) / "changed.motion.json"
            changed_path.write_text(json.dumps(changed), encoding="utf-8")
            out_a, out_b = Path(directory) / "a", Path(directory) / "b"
            a = compile_motion(PROFILE, MOTION, out_a, 500)
            b = compile_motion(PROFILE, changed_path, out_b, 500)
            self.assertNotEqual(a["sha256"], b["sha256"])


if __name__ == "__main__":
    unittest.main()
