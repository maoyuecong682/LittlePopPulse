"""Blender-independent data model for authored key-pose motions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypeAlias
import uuid


SCHEMA_VERSION = "1.0"


def new_id(prefix: str) -> str:
    """Return an application-level stable identifier, unrelated to Blender IDs."""
    return f"{prefix}_{uuid.uuid4().hex}"


@dataclass
class PoseNode:  ###人工捕获的完整姿态
    """One complete, manually authored robot pose."""

    pose_id: str   ##pose的稳定标识
    name: str
    stop: bool   ###true表示stop false表示继续
    joints: dict[str, float]


@dataclass
class TransitionSegment:
    """Move from one named pose to another in a specified time.从一个姿势过度到另外一个姿势"""

    from_pose: str
    to_pose: str
    duration_us: int
    segment_id: str = field(default_factory=lambda: new_id("segment"))
    type: str = field(default="transition", init=False)


@dataclass
class HoldSegment:  ###在一个pose停留多久的时间
    """Keep one pose unchanged for a specified time."""

    pose: str
    duration_us: int
    segment_id: str = field(default_factory=lambda: new_id("segment"))
    type: str = field(default="hold", init=False)


@dataclass
class RepeatSegment:   ###重复A到B再到A的循环 是动作的重复
    """Repeat full A-to-B-to-A cycles."""

    pose_a: str
    pose_b: str
    count: int
    half_cycle_us: int
    segment_id: str = field(default_factory=lambda: new_id("segment"))
    type: str = field(default="repeat", init=False)


MotionSegment: TypeAlias = TransitionSegment | HoldSegment | RepeatSegment   ###一个motion组成部分 可以是过渡 停留 重复


@dataclass
class MotionProject:
    """Complete editable source document consumed by a future compiler."""

    motion_id: str
    robot_id: str
    robot_profile_hash: str
    joint_order: list[str]
    poses: list[PoseNode] = field(default_factory=list)
    timeline: list[MotionSegment] = field(default_factory=list)
    schema_version: str = SCHEMA_VERSION
    units: dict[str, str] = field(
        default_factory=lambda: {"position": "radian", "time": "microsecond"}
    )

    def pose_by_id(self, pose_id: str) -> PoseNode | None:
        return next((pose for pose in self.poses if pose.pose_id == pose_id), None)

    def segment_by_id(self, segment_id: str) -> MotionSegment | None:
        return next(
            (segment for segment in self.timeline if segment.segment_id == segment_id),
            None,
        )
