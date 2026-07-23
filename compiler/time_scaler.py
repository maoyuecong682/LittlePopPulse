"""Deterministic duration extension based on derivative limit ratios."""

from __future__ import annotations

import math


def scale_durations(durations_us: list[int], violations: list[dict]) -> list[int]:
    factors = [1.0] * len(durations_us)
    for item in violations:
        kind = item["type"]
        if kind.startswith("position"):
            # Time cannot repair a pose outside limits; normalized overshoot can
            # sometimes change after adjacent derivatives are recomputed.
            factor = 1.15
        else:
            ratio = abs(item["actual"]) / item["limit"]
            factor = {
                "velocity": ratio,
                "acceleration": math.sqrt(ratio),
                "jerk": ratio ** (1.0 / 3.0),
            }[kind] * 1.05
        index = item["segment_index"]
        factors[index] = max(factors[index], factor)
    return [
        max(value + 1, int(math.ceil(value * factors[index])))
        if factors[index] > 1.0 else value
        for index, value in enumerate(durations_us)
    ]


def apply_durations(nodes, durations_us: list[int]) -> None:
    elapsed = 0
    nodes[0].absolute_time_us = 0
    for node, duration in zip(nodes[1:], durations_us):
        elapsed += duration
        node.absolute_time_us = elapsed
