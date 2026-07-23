"""Per-joint Stop, Pass Through, and Reverse classification."""

from __future__ import annotations

from compiler.compiler_model import TimelineNode


def classify_nodes(nodes: list[TimelineNode], joint_order: tuple[str, ...]) -> None:
    for index, node in enumerate(nodes):
        node.classifications = {}
        for name in joint_order:
            if (
                index == 0
                or index == len(nodes) - 1
                or node.explicit_stop
                or node.hold_boundary
            ):
                kind = "stop"
            else:
                before = node.positions[name] - nodes[index - 1].positions[name]
                after = nodes[index + 1].positions[name] - node.positions[name]
                if before * after < 0.0:
                    kind = "reverse"
                elif before * after > 0.0:
                    kind = "pass_through"
                else:
                    kind = "stop"
            node.classifications[name] = kind
