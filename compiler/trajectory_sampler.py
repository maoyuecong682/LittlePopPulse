"""Fixed integer-index sampling through the canonical evaluator."""

from __future__ import annotations

from compiler.canonical_evaluator import evaluate_trajectory
from compiler.compiler_model import MotionCompileError
from compiler.quantization import quantize_position_rad, quantize_velocity_rad_s


def sample_trajectory(model: dict, sample_rate_hz: int) -> tuple[int, list[dict]]:
    if isinstance(sample_rate_hz, bool) or not isinstance(sample_rate_hz, int):
        raise MotionCompileError("sample_rate_hz must be an integer")
    if sample_rate_hz <= 0 or 1_000_000 % sample_rate_hz:
        raise MotionCompileError("sample_rate_hz must be a positive divisor of 1,000,000")
    step = 1_000_000 // sample_rate_hz
    duration = model["duration_us"]
    times = [index * step for index in range(duration // step + 1)]
    if times[-1] != duration:
        times.append(duration)
    samples = []
    for time_us in times:
        state = evaluate_trajectory(model, time_us)
        samples.append(
            {
                "time_us": time_us,
                "positions": [
                    quantize_position_rad(state[name]["position"])
                    for name in model["joint_order"]
                ],
                "velocities": [
                    quantize_velocity_rad_s(state[name]["velocity"])
                    for name in model["joint_order"]
                ],
            }
        )
    return step, samples
