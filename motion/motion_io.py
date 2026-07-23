"""Stable JSON serialization for authored Motion Projects."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Mapping
import uuid

from motion.motion_model import (
    HoldSegment,
    MotionProject,
    PoseNode,
    RepeatSegment,
    SCHEMA_VERSION,
    TransitionSegment,
)
from motion.motion_validator import MotionAuthoringValidationError, validate_motion_project
from motion.robot_pose_adapter import RobotPoseAdapter


class MotionIOError(ValueError):
    """Raised when an authored motion document cannot be read or decoded."""


def project_to_document(project: MotionProject) -> dict:
    """Convert a project to the compiler-facing, platform-neutral document."""
    poses = {}
    for pose in project.poses:
        poses[pose.pose_id] = {
            "name": pose.name,
            "stop": pose.stop,
            # Twelve decimal places are stable, readable, and substantially
            # finer than the physical resolution represented by these models.
            "joints": {
                name: round(float(pose.joints[name]), 12)
                for name in project.joint_order
            },
        }
    timeline = []
    for segment in project.timeline:
        if isinstance(segment, TransitionSegment):
            item = {
                "id": segment.segment_id,
                "type": "transition",
                "from": segment.from_pose,
                "to": segment.to_pose,
                "duration_us": segment.duration_us,
            }
        elif isinstance(segment, HoldSegment):
            item = {
                "id": segment.segment_id,
                "type": "hold",
                "pose": segment.pose,
                "duration_us": segment.duration_us,
            }
        elif isinstance(segment, RepeatSegment):
            item = {
                "id": segment.segment_id,
                "type": "repeat",
                "between": [segment.pose_a, segment.pose_b],
                "count": segment.count,
                "half_cycle_us": segment.half_cycle_us,
            }
        else:
            raise MotionIOError(f"Unsupported segment type: {type(segment).__name__}")
        timeline.append(item)
    return {
        "schema_version": project.schema_version,
        "motion_id": project.motion_id,
        "robot_profile": {
            "robot_id": project.robot_id,
            "profile_hash": project.robot_profile_hash,
        },
        "units": dict(project.units),
        "joint_order": list(project.joint_order),
        "poses": poses,
        "timeline": timeline,
    }


def _required_string(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise MotionIOError(f"{label} must be a non-empty string")
    return value


def _integer(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise MotionIOError(f"{label} must be an integer")
    return value

### 转换成动作数据模型motionproject
def document_to_project(document: object) -> MotionProject:
    """Decode one schema v1 document without requiring Blender."""
    if not isinstance(document, Mapping):
        raise MotionIOError("Motion document must be a JSON object")
    if document.get("schema_version") != SCHEMA_VERSION:
        raise MotionIOError(f"Unsupported schema_version: {document.get('schema_version')!r}")
    profile = document.get("robot_profile")
    if not isinstance(profile, Mapping):
        raise MotionIOError("robot_profile must be an object")
    joint_order = document.get("joint_order")
    if not isinstance(joint_order, list) or any(not isinstance(name, str) for name in joint_order):
        raise MotionIOError("joint_order must be a string array")
    units = document.get("units")
    if not isinstance(units, Mapping):
        raise MotionIOError("units must be an object")
    raw_poses = document.get("poses")
    if not isinstance(raw_poses, Mapping):
        raise MotionIOError("poses must be an object")
    poses = []
    for pose_id, item in raw_poses.items():
        if not isinstance(item, Mapping):
            raise MotionIOError(f"Pose {pose_id} must be an object")
        joints = item.get("joints")
        if not isinstance(joints, Mapping):
            raise MotionIOError(f"Pose {pose_id}.joints must be an object")
        stop = item.get("stop")
        if not isinstance(stop, bool):
            raise MotionIOError(f"Pose {pose_id}.stop must be boolean")
        poses.append(
            PoseNode(
                pose_id=_required_string(pose_id, "Pose ID"),
                name=_required_string(item.get("name", pose_id), f"Pose {pose_id}.name"),
                stop=stop,
                joints=dict(joints),
            )
        )
    raw_timeline = document.get("timeline")
    if not isinstance(raw_timeline, list):
        raise MotionIOError("timeline must be an array")
    timeline = []
    for index, item in enumerate(raw_timeline):
        if not isinstance(item, Mapping):
            raise MotionIOError(f"Timeline segment {index} must be an object")
        segment_id = _required_string(item.get("id"), f"Timeline segment {index}.id")
        kind = item.get("type")
        if kind == "transition":
            segment = TransitionSegment(
                from_pose=_required_string(item.get("from"), f"Segment {index}.from"),
                to_pose=_required_string(item.get("to"), f"Segment {index}.to"),
                duration_us=_integer(item.get("duration_us"), f"Segment {index}.duration_us"),
                segment_id=segment_id,
            )
        elif kind == "hold":
            segment = HoldSegment(
                pose=_required_string(item.get("pose"), f"Segment {index}.pose"),
                duration_us=_integer(item.get("duration_us"), f"Segment {index}.duration_us"),
                segment_id=segment_id,
            )
        elif kind == "repeat":
            between = item.get("between")
            if not isinstance(between, list) or len(between) != 2:
                raise MotionIOError(f"Segment {index}.between must contain two Pose IDs")
            segment = RepeatSegment(
                pose_a=_required_string(between[0], f"Segment {index}.between[0]"),
                pose_b=_required_string(between[1], f"Segment {index}.between[1]"),
                count=_integer(item.get("count"), f"Segment {index}.count"),
                half_cycle_us=_integer(item.get("half_cycle_us"), f"Segment {index}.half_cycle_us"),
                segment_id=segment_id,
            )
        else:
            raise MotionIOError(f"Unsupported Timeline segment type: {kind!r}")
        timeline.append(segment)
    return MotionProject(
        schema_version=SCHEMA_VERSION,
        motion_id=_required_string(document.get("motion_id"), "motion_id"),
        robot_id=_required_string(profile.get("robot_id"), "robot_profile.robot_id"),
        robot_profile_hash=_required_string(
            profile.get("profile_hash"), "robot_profile.profile_hash"
        ),
        joint_order=list(joint_order),
        poses=poses,
        timeline=timeline,
        units=dict(units),
    )


def save_motion(project: MotionProject, path: str | Path, robot: RobotPoseAdapter) -> None:
    """Validate and atomically save one UTF-8 authored motion file."""
    validate_motion_project(project, robot)
    path = Path(path)
    rendered = json.dumps(
        project_to_document(project), ensure_ascii=False, indent=2, allow_nan=False
    ) + "\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            temporary.write_text(rendered, encoding="utf-8")
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    except OSError as error:
        raise MotionIOError(f"Cannot write Motion file {path}: {error}") from error


def load_motion(path: str | Path, robot: RobotPoseAdapter) -> MotionProject:
    """Load and fully validate a project against the active Robot Profile."""
    path = Path(path)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise MotionIOError(f"Motion file not found: {path}") from error
    except json.JSONDecodeError as error:
        raise MotionIOError(f"Invalid Motion JSON {path}: {error}") from error
    except OSError as error:
        raise MotionIOError(f"Cannot read Motion file {path}: {error}") from error
    project = document_to_project(document)
    try:
        validate_motion_project(project, robot)
    except MotionAuthoringValidationError as error:
        raise MotionIOError(str(error)) from error
    return project
