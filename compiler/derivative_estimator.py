"""Monotonic non-uniform node derivative estimation."""

from __future__ import annotations

from compiler.compiler_model import TimelineNode


def estimate_node_derivatives(
    nodes: list[TimelineNode], joint_order: tuple[str, ...]
) -> list[dict]:
    """Set velocity and the replaceable v1 acceleration estimate (zero)."""
    notices = []
    for index, node in enumerate(nodes):
        node.velocities, node.accelerations = {}, {}
        for name in joint_order:
            velocity = 0.0
            if node.classifications[name] == "pass_through":
                h0 = (node.absolute_time_us - nodes[index - 1].absolute_time_us) / 1e6
                h1 = (nodes[index + 1].absolute_time_us - node.absolute_time_us) / 1e6
                d0 = (node.positions[name] - nodes[index - 1].positions[name]) / h0
                d1 = (nodes[index + 1].positions[name] - node.positions[name]) / h1
                if d0 * d1 > 0.0:
                    # PCHIP weighted harmonic mean: non-uniform and monotonicity preserving.
                    w1, w2 = 2.0 * h1 + h0, h1 + 2.0 * h0
                    velocity = (w1 + w2) / (w1 / d0 + w2 / d1)
            node.velocities[name] = float(velocity)
            node.accelerations[name] = 0.0
    return notices
