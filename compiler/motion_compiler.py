"""End-to-end standard Motion Compiler."""

from __future__ import annotations

import json
from pathlib import Path

from compiler.compiler_model import (
    COMPILER_VERSION,
    MODEL_SCHEMA_VERSION,
    MotionCompileError,
    canonical_json_bytes,
    sha256_hex,
)
from compiler.compiler_report import make_report
from compiler.derivative_estimator import estimate_node_derivatives
from compiler.motion_parser import load_motion_source, load_robot_profile
from compiler.node_classifier import classify_nodes
from compiler.quintic_hermite import build_segments
from compiler.time_scaler import apply_durations, scale_durations
from compiler.timeline_expander import expand_timeline
from compiler.trajectory_binary import write_trajectory_binary
from compiler.trajectory_sampler import sample_trajectory
from compiler.trajectory_validator import validate_c2, validate_segments


def _model(project, profile, source_hash, nodes):
    return {
        "schema_version": MODEL_SCHEMA_VERSION,
        "compiler_version": COMPILER_VERSION,
        "motion_id": project.motion_id,
        "robot_id": profile.robot_id,
        "robot_profile_hash": profile.profile_hash,
        "source_motion_hash": source_hash,
        "joint_order": list(profile.joint_order),
        "duration_us": nodes[-1].absolute_time_us,
        "continuity": "C2",
        "float_model": "IEEE-754 binary64",
        "time_normalization": "s=(time_us-start_time_us)/duration_us, 0<=s<=1",
        "interval_rule": "left_closed_right_open_final_closed",
        "evaluator": "compiler.canonical_evaluator.evaluate_trajectory",
        "segments": build_segments(nodes, profile.joint_order),
    }


def compile_motion(
    robot_profile_path, motion_path, output_dir, sample_rate_hz: int = 1000,
    *, max_retries: int = 12,
):
    profile = load_robot_profile(robot_profile_path)
    project, source_document, source_hash = load_motion_source(motion_path, profile)
    nodes = expand_timeline(project)
    durations = [
        right.absolute_time_us - left.absolute_time_us for left, right in zip(nodes, nodes[1:])
    ]
    notices, violations, scaling_history = [], [], []
    for retry in range(max_retries + 1):
        apply_durations(nodes, durations)
        classify_nodes(nodes, profile.joint_order)
        notices.extend(estimate_node_derivatives(nodes, profile.joint_order))
        model = _model(project, profile, source_hash, nodes)
        validate_c2(model)
        violations = validate_segments(model, profile)
        if not violations:
            break
        if retry == max_retries:
            item = max(
                violations,
                key=lambda x: abs(x["actual"]) / max(abs(x["limit"]), 1e-30),
            )
            raise MotionCompileError(
                "Trajectory remains over limit after time scaling: "
                f"joint={item['joint']}, time_us={item['time_us']}, "
                f"type={item['type']}, actual={item['actual']}, limit={item['limit']}"
            )
        worst_by_type = {}
        for item in violations:
            ratio = (
                abs(item["actual"]) / item["limit"]
                if item["type"] in {"velocity", "acceleration", "jerk"}
                else None
            )
            current = worst_by_type.get(item["type"])
            if current is None or (ratio or 0.0) > (current.get("ratio") or 0.0):
                worst_by_type[item["type"]] = {
                    "joint": item["joint"],
                    "time_us": item["time_us"],
                    "actual": item["actual"],
                    "limit": item["limit"],
                    "ratio": ratio,
                }
        scaling_history.append(
            {
                "retry": retry + 1,
                "violation_count": len(violations),
                "worst_by_type": worst_by_type,
            }
        )
        durations = scale_durations(durations, violations)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    model_path = output / f"{project.motion_id}.trajectory_model.json"
    binary_path = output / f"{project.motion_id}.trajectory.bin"
    debug_path = output / f"{project.motion_id}.trajectory_debug.json"
    report_path = output / f"{project.motion_id}.compile_report.json"
    model_bytes = canonical_json_bytes(model)
    model_hash = sha256_hex(model_bytes)
    model_path.write_bytes(model_bytes + b"\n")
    time_step_us, samples = sample_trajectory(model, sample_rate_hz)
    binary_sha = write_trajectory_binary(
        binary_path,
        model=model,
        samples=samples,
        sample_rate_hz=sample_rate_hz,
        time_step_us=time_step_us,
        trajectory_model_hash=model_hash,
    )
    report = make_report(profile, retry, notices, scaling_history)
    report.update(
        {
            "motion_id": project.motion_id,
            "source_motion_hash": source_hash,
            "trajectory_model_hash": model_hash,
            "trajectory_binary_sha256": binary_sha,
            "original_duration_us": sum(
                (
                    s.duration_us if hasattr(s, "duration_us")
                    else s.count * 2 * s.half_cycle_us
                )
                for s in project.timeline
            ),
            "compiled_duration_us": model["duration_us"],
            "sample_rate_hz": sample_rate_hz,
            "sample_count": len(samples),
        }
    )
    debug = {
        "expanded_nodes": [
            {
                "absolute_time_us": n.absolute_time_us,
                "pose_id": n.pose_id,
                "positions": n.positions,
                "stop": n.explicit_stop,
                "hold_boundary": n.hold_boundary,
                "source": n.source,
                "classifications": n.classifications,
                "velocities": n.velocities,
                "accelerations": n.accelerations,
            }
            for n in nodes
        ],
        "final_limit_violations": violations,
    }
    debug_path.write_bytes(canonical_json_bytes(debug) + b"\n")
    report_path.write_bytes(canonical_json_bytes(report) + b"\n")
    return {
        "trajectory_model_path": str(model_path),
        "trajectory_binary_path": str(binary_path),
        "debug_json_path": str(debug_path),
        "compile_report_path": str(report_path),
        "compile_report": report,
        "sha256": binary_sha,
    }
