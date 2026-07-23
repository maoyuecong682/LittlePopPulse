"""Shared compiler data structures and stable serialization helpers."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from typing import Any


COMPILER_VERSION = "1.0.0"
MODEL_SCHEMA_VERSION = "1.0"


class MotionCompileError(ValueError):
    """A deterministic compilation failure with an actionable message."""


@dataclass(frozen=True)
class JointLimit:
    lower: float
    upper: float
    default: float
    max_velocity: float
    max_acceleration: float
    max_jerk: float
    sources: dict[str, str]


@dataclass(frozen=True)
class RobotProfile:
    robot_id: str
    profile_hash: str
    joint_order: tuple[str, ...]
    joints: dict[str, JointLimit]
    units: dict[str, str]


@dataclass
class TimelineNode:
    absolute_time_us: int
    pose_id: str
    positions: dict[str, float]
    explicit_stop: bool
    hold_boundary: bool
    source: dict[str, Any]
    classifications: dict[str, str] | None = None
    velocities: dict[str, float] | None = None
    accelerations: dict[str, float] | None = None


def canonical_json_bytes(value: object) -> bytes:
    """UTF-8 canonical JSON used for every compiler hash."""
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def sha256_hex(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()
