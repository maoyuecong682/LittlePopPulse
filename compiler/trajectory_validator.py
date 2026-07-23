"""Analytic/dense validation of continuous trajectory limits and C2 joins."""

from __future__ import annotations

from compiler.canonical_evaluator import evaluate_coefficients


def validate_segments(model: dict, profile, samples_per_segment: int = 1000) -> list[dict]:
    violations = []
    for segment in model["segments"]:
        duration = segment["duration_us"]
        # Endpoints plus deterministic high-density interior coverage.
        for sample_index in range(samples_per_segment + 1):
            s = sample_index / samples_per_segment
            time_us = segment["start_time_us"] + round(duration * sample_index / samples_per_segment)
            for name in model["joint_order"]:
                state = evaluate_coefficients(segment["coefficients"][name], s, duration)
                limit = profile.joints[name]
                checks = (
                    ("position_min", limit.lower - state["position"], 0.0, state["position"], limit.lower),
                    ("position_max", state["position"] - limit.upper, 0.0, state["position"], limit.upper),
                    ("velocity", abs(state["velocity"]), limit.max_velocity, state["velocity"], limit.max_velocity),
                    ("acceleration", abs(state["acceleration"]), limit.max_acceleration, state["acceleration"], limit.max_acceleration),
                    ("jerk", abs(state["jerk"]), limit.max_jerk, state["jerk"], limit.max_jerk),
                )
                for kind, magnitude, allowed, actual, threshold in checks:
                    if magnitude > allowed + 1e-10:
                        violations.append(
                            {
                                "segment_index": segment["index"],
                                "joint": name,
                                "time_us": time_us,
                                "type": kind,
                                "actual": actual,
                                "limit": threshold,
                            }
                        )
    return violations


def validate_c2(model: dict, tolerance: float = 1e-9) -> None:
    for left, right in zip(model["segments"], model["segments"][1:]):
        for name in model["joint_order"]:
            end = evaluate_coefficients(left["coefficients"][name], 1.0, left["duration_us"])
            start = evaluate_coefficients(right["coefficients"][name], 0.0, right["duration_us"])
            for derivative in ("position", "velocity", "acceleration"):
                if abs(end[derivative] - start[derivative]) > tolerance:
                    raise ValueError(
                        f"C2 failure at {right['start_time_us']}us, {name}, {derivative}"
                    )
