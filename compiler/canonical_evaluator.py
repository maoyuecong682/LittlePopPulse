"""The single canonical analytic Horner evaluator for compiler and previews."""

from __future__ import annotations

from bisect import bisect_right
import math

from compiler.compiler_model import MotionCompileError


def evaluate_coefficients(coefficients, s: float, duration_us: int) -> dict[str, float]:
    """Evaluate q/v/a/j with fixed operation ordering."""
    c0, c1, c2, c3, c4, c5 = (float(x) for x in coefficients)
    s = float(s)
    duration_s = float(duration_us) / 1_000_000.0
    position = (((((c5 * s + c4) * s + c3) * s + c2) * s + c1) * s + c0)
    velocity_s = ((((5.0 * c5 * s + 4.0 * c4) * s + 3.0 * c3) * s + 2.0 * c2) * s + c1)
    acceleration_s = (((20.0 * c5 * s + 12.0 * c4) * s + 6.0 * c3) * s + 2.0 * c2)
    jerk_s = ((60.0 * c5 * s + 24.0 * c4) * s + 6.0 * c3)
    return {
        "position": position,
        "velocity": velocity_s / duration_s,
        "acceleration": acceleration_s / (duration_s * duration_s),
        "jerk": jerk_s / (duration_s * duration_s * duration_s),
    }


def evaluate_trajectory(model: dict, time_us: int) -> dict[str, dict[str, float]]:
    if isinstance(time_us, bool) or not isinstance(time_us, int):
        raise MotionCompileError("time_us must be an integer")
    duration = model["duration_us"]
    if time_us < 0 or time_us > duration:
        raise MotionCompileError(f"time_us must be within [0, {duration}]")
    segments = model["segments"]
    ends = [segment["end_time_us"] for segment in segments]
    index = min(bisect_right(ends, time_us), len(segments) - 1)
    segment = segments[index]
    s = (time_us - segment["start_time_us"]) / segment["duration_us"]
    result = {
        name: evaluate_coefficients(segment["coefficients"][name], s, segment["duration_us"])
        for name in model["joint_order"]
    }
    if not all(math.isfinite(v) for state in result.values() for v in state.values()):
        raise MotionCompileError("Trajectory evaluation produced a non-finite value")
    return result
