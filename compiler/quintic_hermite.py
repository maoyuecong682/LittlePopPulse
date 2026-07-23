"""Normalized-time quintic Hermite coefficient construction."""

from __future__ import annotations


def quintic_coefficients(
    q0: float, v0: float, a0: float, q1: float, v1: float, a1: float, duration_s: float
) -> list[float]:
    t, t2 = float(duration_s), float(duration_s) * float(duration_s)
    delta = float(q1) - float(q0)
    return [
        float(q0),
        float(v0) * t,
        0.5 * float(a0) * t2,
        10.0 * delta - 6.0 * v0 * t - 4.0 * v1 * t - 1.5 * a0 * t2 + 0.5 * a1 * t2,
        -15.0 * delta + 8.0 * v0 * t + 7.0 * v1 * t + 1.5 * a0 * t2 - a1 * t2,
        6.0 * delta - 3.0 * (v0 + v1) * t - 0.5 * (a0 - a1) * t2,
    ]


def build_segments(nodes, joint_order):
    segments = []
    for index, (left, right) in enumerate(zip(nodes, nodes[1:])):
        duration_us = right.absolute_time_us - left.absolute_time_us
        duration_s = duration_us / 1e6
        coefficients = {
            name: quintic_coefficients(
                left.positions[name], left.velocities[name], left.accelerations[name],
                right.positions[name], right.velocities[name], right.accelerations[name],
                duration_s,
            )
            for name in joint_order
        }
        segments.append(
            {
                "index": index,
                "start_time_us": left.absolute_time_us,
                "end_time_us": right.absolute_time_us,
                "duration_us": duration_us,
                "source": right.source,
                "coefficients": coefficients,
            }
        )
    return segments
