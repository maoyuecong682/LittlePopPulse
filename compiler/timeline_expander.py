"""Expand abstract authoring segments onto a strict integer-microsecond axis."""

from __future__ import annotations

from compiler.compiler_model import MotionCompileError, TimelineNode
from motion.motion_model import HoldSegment, RepeatSegment, TransitionSegment

## 把transition hold repeat段展开成时间轴节点 翻译成是按照时间顺序的动作序列
def expand_timeline(project) -> list[TimelineNode]:
    poses = {pose.pose_id: pose for pose in project.poses}
    first = project.timeline[0]
    start_id = (
        first.from_pose if isinstance(first, TransitionSegment)
        else first.pose if isinstance(first, HoldSegment)
        else first.pose_a
    )
    start = poses[start_id]
    nodes = [
        TimelineNode(
            0, start_id, dict(start.joints), start.stop, isinstance(first, HoldSegment),
            {"segment_id": first.segment_id, "kind": "start"},
        )
    ]

    def append(pose_id: str, duration_us: int, segment, kind: str, hold=False) -> None:
        if duration_us <= 0:
            raise MotionCompileError("All expanded durations must be positive")
        pose = poses[pose_id]
        nodes.append(
            TimelineNode(
                nodes[-1].absolute_time_us + duration_us,
                pose_id,
                dict(pose.joints),
                pose.stop,
                hold,
                {"segment_id": segment.segment_id, "kind": kind},
            )
        )

    current = start_id
    for segment in project.timeline:
        if isinstance(segment, TransitionSegment):
            if current != segment.from_pose:
                raise MotionCompileError(
                    f"Timeline discontinuity: expected {current}, got {segment.from_pose}"
                )
            append(segment.to_pose, segment.duration_us, segment, "transition")
            current = segment.to_pose
        elif isinstance(segment, HoldSegment):
            if current != segment.pose:
                raise MotionCompileError(
                    f"Hold would jump from {current} to {segment.pose}"
                )
            nodes[-1].hold_boundary = True
            append(segment.pose, segment.duration_us, segment, "hold", True)
        elif isinstance(segment, RepeatSegment):
            if current != segment.pose_a:
                raise MotionCompileError(
                    f"Repeat would jump from {current} to {segment.pose_a}"
                )
            for cycle in range(segment.count):
                append(segment.pose_b, segment.half_cycle_us, segment, f"repeat:{cycle}:A-B")
                append(segment.pose_a, segment.half_cycle_us, segment, f"repeat:{cycle}:B-A")
            current = segment.pose_a
        else:
            raise MotionCompileError(f"Unsupported segment {type(segment).__name__}")
    if any(b.absolute_time_us <= a.absolute_time_us for a, b in zip(nodes, nodes[1:])):
        raise MotionCompileError("Expanded node times must be strictly increasing")
    return nodes
