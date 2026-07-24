"""Strict Robot Description/Profile and authored Motion parsers."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Mapping

from compiler.compiler_model import (
    JointLimit,
    MotionCompileError,
    RobotProfile,
    canonical_json_bytes,
    sha256_hex,
)
from motion.motion_io import document_to_project
from motion.motion_validator import MotionAuthoringValidationError


DEFAULT_MAX_ACCELERATION = 4.0
DEFAULT_MAX_JERK = 40.0


def _read_json(path: str | Path) -> dict:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise MotionCompileError(f"Cannot read JSON {path}: {error}") from error
    if not isinstance(value, dict):
        raise MotionCompileError(f"JSON root must be an object: {path}")
    return value


def load_robot_profile(path: str | Path) -> RobotProfile:
    """Read format-v2 Robot Description or an explicit compiler profile."""
    data = _read_json(path)
    robot = data.get("robot")
    raw_joints = data.get("joints")
    if not isinstance(robot, Mapping) or not isinstance(raw_joints, Mapping):
        raise MotionCompileError("Robot Profile requires robot and joints objects")
    robot_id = robot.get("id")
    build = data.get("_build", {})
    profile_hash = data.get("profile_hash")
    if profile_hash is None and isinstance(build, Mapping):
        profile_hash = build.get("urdf_sha256")
    if not isinstance(robot_id, str) or not isinstance(profile_hash, str):
        raise MotionCompileError("Robot Profile identity is incomplete")
    active = data.get("active_joint_list")
    if not isinstance(active, list):
        active = [
            name for name, spec in raw_joints.items()
            if isinstance(spec, Mapping) and spec.get("control_mode", "active") == "active"
        ]
    explicit_order = data.get("joint_order")
    order = list(explicit_order) if isinstance(explicit_order, list) else list(active)
    if not order or len(order) != len(set(order)) or set(order) != set(active):
        raise MotionCompileError(
            "Robot Profile joint_order must exactly cover active_joint_list"
        )

    result = {}
    for name in order:
        spec = raw_joints[name]
        limits = spec.get("limits") if isinstance(spec, Mapping) else None
        if not isinstance(limits, Mapping):
            raise MotionCompileError(f"Joint {name} has no limits")
        try:
            lower, upper = float(limits["lower"]), float(limits["upper"])
            default = float(spec.get("default", 0.0))
            velocity = float(limits["velocity"])
            acceleration = float(limits.get("acceleration", DEFAULT_MAX_ACCELERATION))
            jerk = float(limits.get("jerk", DEFAULT_MAX_JERK))
        except (KeyError, TypeError, ValueError) as error:
            raise MotionCompileError(f"Invalid limits for joint {name}") from error
        values = (lower, upper, default, velocity, acceleration, jerk)
        if not all(math.isfinite(x) for x in values) or lower > upper:
            raise MotionCompileError(f"Non-finite or reversed limits for joint {name}")
        if velocity <= 0 or acceleration <= 0 or jerk <= 0:
            raise MotionCompileError(f"Dynamic limits for {name} must be positive")
        result[name] = JointLimit(
            lower, upper, default, velocity, acceleration, jerk,
            {
                "position": "robot_profile",
                "default": "robot_profile",
                "velocity": "robot_profile",
                "acceleration": (
                    "robot_profile" if "acceleration" in limits else "compiler_default"
                ),
                "jerk": "robot_profile" if "jerk" in limits else "compiler_default",
            },
        )
    return RobotProfile(
        robot_id,
        profile_hash,
        tuple(order),
        result,
        {
            "position": "radian",
            "velocity": "radian_per_second",
            "acceleration": "radian_per_second_squared",
            "jerk": "radian_per_second_cubed",
            "time": "microsecond",
        },
    )


def load_motion_source(path: str | Path, profile: RobotProfile):
    document = _read_json(path)
    source_hash = sha256_hex(canonical_json_bytes(document))
    try:
        project = document_to_project(document)
    except (ValueError, TypeError) as error:
        raise MotionCompileError(str(error)) from error
    if project.robot_id != profile.robot_id:
        raise MotionCompileError("Motion robot_id does not match Robot Profile")
    if project.robot_profile_hash != profile.profile_hash:
        raise MotionCompileError("Motion profile_hash does not match Robot Profile")
    if tuple(project.joint_order) != profile.joint_order:
        raise MotionCompileError("Motion joint_order does not match Robot Profile")
    if project.units != {"position": "radian", "time": "microsecond"}:
        raise MotionCompileError("Motion units must be radian/microsecond")
    pose_ids = set()
    for pose in project.poses:
        if pose.pose_id in pose_ids:
            raise MotionCompileError(f"Duplicate Pose ID: {pose.pose_id}")
        pose_ids.add(pose.pose_id)
        if set(pose.joints) != set(profile.joint_order):
            raise MotionCompileError(f"Pose {pose.pose_id} must contain every joint")
        for name in profile.joint_order:
            value = pose.joints[name]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise MotionCompileError(f"Pose {pose.pose_id}.{name} must be numeric")
            value = float(value)
            limit = profile.joints[name]
            if not math.isfinite(value) or not limit.lower <= value <= limit.upper:
                raise MotionCompileError(
                    f"Pose {pose.pose_id}.{name}={value} outside "
                    f"[{limit.lower}, {limit.upper}]"
                )
            pose.joints[name] = value
    # Reuse authoring validation through a small profile adapter.
    class Adapter:
        def get_robot_id(self): return profile.robot_id
        def get_robot_profile_hash(self): return profile.profile_hash
        def get_joint_order(self): return list(profile.joint_order)
        def get_joint_limits(self):
            from motion.robot_pose_adapter import JointPositionLimit
            return {
                n: JointPositionLimit(v.lower, v.upper) for n, v in profile.joints.items()
            }
    from motion.motion_validator import validate_motion_project
    try:
        validate_motion_project(project, Adapter())
    except MotionAuthoringValidationError as error:
        raise MotionCompileError(str(error)) from error
    return project, document, source_hash
