"""Validation rules for authored key-pose motion projects."""

from __future__ import annotations

import math

from motion.motion_model import (
    HoldSegment,
    MotionProject,
    RepeatSegment,
    SCHEMA_VERSION,
    TransitionSegment,
)
from motion.robot_pose_adapter import RobotPoseAdapter


class MotionAuthoringValidationError(ValueError):
    """Raised when an authored motion is incomplete or incompatible."""


def _positive_integer(value: object, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise MotionAuthoringValidationError(f"{label} must be a positive integer")


def validate_pose_values(  ###判断motion project 是否完整合法
    values: dict[str, float],
    joint_order: list[str],
    robot: RobotPoseAdapter,
) -> dict[str, float]:
    """Return normalized values after strict completeness and limit checks."""
    if not isinstance(values, dict) or set(values) != set(joint_order):
        missing = sorted(set(joint_order) - set(values if isinstance(values, dict) else ()))
        unknown = sorted(set(values if isinstance(values, dict) else ()) - set(joint_order))
        raise MotionAuthoringValidationError(
            f"Pose joints must exactly match joint_order; missing={missing}, unknown={unknown}"
        )
    limits = robot.get_joint_limits()
    normalized = {}
    for name in joint_order:
        value = values[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise MotionAuthoringValidationError(f"Pose joint {name} must be numeric")
        number = float(value)
        if not math.isfinite(number):
            raise MotionAuthoringValidationError(f"Pose joint {name} must be finite")
        limit = limits[name]
        if limit.position_limited and not limit.lower <= number <= limit.upper:
            raise MotionAuthoringValidationError(
                f"Pose joint {name}={number} is outside [{limit.lower}, {limit.upper}]"
            )
        normalized[name] = number
    return normalized


def segment_endpoints(segment) -> tuple[str, str]:  ##segment从哪个pose到哪个pose
    if isinstance(segment, TransitionSegment):
        return segment.from_pose, segment.to_pose
    if isinstance(segment, HoldSegment):
        return segment.pose, segment.pose
    if isinstance(segment, RepeatSegment):
        return segment.pose_a, segment.pose_a
    raise MotionAuthoringValidationError(f"Unsupported segment type: {type(segment).__name__}")


def calculate_duration_us(project: MotionProject) -> int:   ###整个动作总时常
    total = 0
    for segment in project.timeline:
        if isinstance(segment, (TransitionSegment, HoldSegment)):
            total += segment.duration_us
        elif isinstance(segment, RepeatSegment):
            total += segment.count * 2 * segment.half_cycle_us
        else:
            raise MotionAuthoringValidationError(
                f"Unsupported segment type: {type(segment).__name__}"
            )
    return total


def validate_motion_project(project: MotionProject, robot: RobotPoseAdapter) -> int:
    """Validate a project against the active Robot Profile and return duration."""
    if project.schema_version != SCHEMA_VERSION:##动作名称
        raise MotionAuthoringValidationError(
            f"Unsupported schema_version: {project.schema_version!r}"
        )
    if not isinstance(project.motion_id, str) or not project.motion_id.strip():
        raise MotionAuthoringValidationError("motion_id must be non-empty")
    if not project.robot_id or not project.robot_profile_hash:
        raise MotionAuthoringValidationError("Robot Profile identity is missing")
    if project.robot_id != robot.get_robot_id():
        raise MotionAuthoringValidationError("Motion robot_id does not match current robot")
    if project.robot_profile_hash != robot.get_robot_profile_hash():
        raise MotionAuthoringValidationError("Motion Robot Profile hash does not match current robot")
    if not project.joint_order or len(project.joint_order) != len(set(project.joint_order)):
        raise MotionAuthoringValidationError("joint_order must be non-empty and unique")
    if project.joint_order != robot.get_joint_order():
        raise MotionAuthoringValidationError("joint_order does not match current Robot Profile")
    if project.units != {"position": "radian", "time": "microsecond"}:
        raise MotionAuthoringValidationError("Motion units must be radian/microsecond")

    pose_ids, pose_names = set(), set()
    for pose in project.poses:
        if not pose.pose_id or not pose.name.strip():
            raise MotionAuthoringValidationError("Pose ID and name must be non-empty")
        if pose.pose_id in pose_ids or pose.name in pose_names:
            raise MotionAuthoringValidationError(f"Duplicate Pose name or ID: {pose.name}")
        if not isinstance(pose.stop, bool):
            raise MotionAuthoringValidationError(f"Pose {pose.name} stop must be boolean")
        validate_pose_values(pose.joints, project.joint_order, robot)
        pose_ids.add(pose.pose_id)
        pose_names.add(pose.name)

    if not project.timeline:
        raise MotionAuthoringValidationError("Timeline must contain at least one segment")
    segment_ids = set()
    previous_end = None
    for index, segment in enumerate(project.timeline):
        if not segment.segment_id or segment.segment_id in segment_ids:
            raise MotionAuthoringValidationError("Segment IDs must be non-empty and unique")
        segment_ids.add(segment.segment_id)
        if isinstance(segment, TransitionSegment):
            _positive_integer(segment.duration_us, f"Segment {index} duration_us")
            if segment.from_pose == segment.to_pose:
                raise MotionAuthoringValidationError("Transition poses must be different")
            references = (segment.from_pose, segment.to_pose)
        elif isinstance(segment, HoldSegment):
            _positive_integer(segment.duration_us, f"Segment {index} duration_us")
            references = (segment.pose,)
        elif isinstance(segment, RepeatSegment):
            _positive_integer(segment.count, f"Segment {index} count")
            _positive_integer(segment.half_cycle_us, f"Segment {index} half_cycle_us")
            if segment.pose_a == segment.pose_b:
                raise MotionAuthoringValidationError("Repeat poses must be different")
            references = (segment.pose_a, segment.pose_b)
        else:
            raise MotionAuthoringValidationError(
                f"Unsupported segment type: {type(segment).__name__}"
            )
        missing = [reference for reference in references if reference not in pose_ids]
        if missing:
            raise MotionAuthoringValidationError(
                f"Segment {index} references missing Pose IDs: {missing}"
            )
        start, end = segment_endpoints(segment)
        if previous_end is not None and start != previous_end:
            raise MotionAuthoringValidationError(
                f"Timeline break before segment {index}: expected {previous_end}, got {start}"
            )
        previous_end = end
    return calculate_duration_us(project)
