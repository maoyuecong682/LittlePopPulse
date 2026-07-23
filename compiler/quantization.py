"""Central round-half-to-even fixed-point quantization."""

from __future__ import annotations

import math

from compiler.compiler_model import MotionCompileError


INT32_MIN = -(2**31)
INT32_MAX = 2**31 - 1
SCALE = 1_000_000
ROUNDING_RULE_ID = 1
ROUNDING_RULE = "round_half_to_even"


def round_half_to_even(value: float) -> int:
    if not math.isfinite(value):
        raise MotionCompileError("Cannot quantize a non-finite value")
    sign = -1 if value < 0.0 else 1
    absolute = abs(value)
    lower = math.floor(absolute)
    fraction = absolute - lower
    if fraction > 0.5 or (fraction == 0.5 and lower % 2 == 1):
        lower += 1
    return sign * lower


def _quantize(value: float) -> int:
    result = round_half_to_even(float(value) * SCALE)
    if not INT32_MIN <= result <= INT32_MAX:
        raise MotionCompileError(f"Quantized int32 overflow: {result}")
    return result


def quantize_position_rad(value: float) -> int:
    return _quantize(value)


def quantize_velocity_rad_s(value: float) -> int:
    return _quantize(value)
