"""Validated joint control backed only by robot_description.json."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Mapping, Protocol

from robot.project_config import project_path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DESCRIPTION_PATH = project_path("description")


class JointControlError(ValueError):
    """Base error for invalid joint commands."""


class UnknownJointError(JointControlError):
    """Raised when a command references a joint outside the description."""


class JointLimitError(JointControlError):
    """Raised when a target is outside a joint's position limits."""


class MimicJointControlError(JointControlError):
    """Raised when a command tries to control a mechanically driven joint."""


class JointInterface(Protocol):
    """Minimal backend contract used by JointController."""

    def set_joint_values(self, values: Mapping[str, float], joints: Mapping[str, dict]) -> None:
        ...


class JointController:
    """Validate absolute joint targets and send them to a backend atomically."""

    def __init__(
        self,
        interface: JointInterface,
        description_path: Path = DEFAULT_DESCRIPTION_PATH,
    ) -> None:
        self.interface = interface
        self.description_path = Path(description_path)
        self.description = self._load_description()
        self.all_joints: dict[str, dict] = self.description["joints"]
        self.active_joint_list = list(self.description["active_joint_list"])
        self.joints: dict[str, dict] = {
            name: self.all_joints[name] for name in self.active_joint_list
        }
        self._values = {
            name: float(joint["default"])
            for name, joint in self.joints.items()
        }

##加载机器人描述文件
    def _load_description(self) -> dict:
        try:
            description = json.loads(self.description_path.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise JointControlError(
                f"Robot description not found: {self.description_path}"
            ) from error
        except json.JSONDecodeError as error:
            raise JointControlError(
                f"Invalid robot description JSON: {self.description_path}: {error}"
            ) from error

        if not isinstance(description.get("joints"), dict):
            raise JointControlError("Robot description must contain a joints object")
        active = description.get("active_joint_list")
        if (
            not isinstance(active, list)
            or len(active) != len(set(active))
            or any(name not in description["joints"] for name in active)
        ):
            raise JointControlError(
                "Robot description must contain a valid active_joint_list"
            )
        return description
##验证关节值是否在限制范围内，并且返回一个新的字典
    def _validated_value(self, joint_name: str, value: float, clamp: bool) -> float:
        if joint_name in self.all_joints:
            mode = self.all_joints[joint_name].get("control_mode")
            if mode == "mimic":
                raise MimicJointControlError(
                    "This joint is a mimic joint and cannot be controlled directly."
                )
            if mode == "fixed":
                raise JointControlError(
                    "This joint is fixed and cannot be controlled directly."
                )
        if joint_name not in self.joints:
            raise UnknownJointError(f"Unknown controllable joint: {joint_name}")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise JointControlError(f"Joint value must be numeric: {joint_name}={value!r}")
        value = float(value)
        if not math.isfinite(value):
            raise JointControlError(f"Joint value must be finite: {joint_name}={value!r}")

        limits = self.joints[joint_name]["limits"]
        if not self.joints[joint_name].get("position_limited", True):
            return value
        lower = float(limits["lower"])
        upper = float(limits["upper"])
        if clamp:
            return min(max(value, lower), upper)
        if not lower <= value <= upper:
            raise JointLimitError(
                f"{joint_name} target {value} rad is outside [{lower}, {upper}] rad"
            )
        return value

    def set_joint_value(self, joint_name: str, value: float, *, clamp: bool = False) -> None:
        self.set_joint_values({joint_name: value}, clamp=clamp)

    def set_joint_values(
        self,
        values: Mapping[str, float],
        *,
        clamp: bool = False,
    ) -> None:
        if not isinstance(values, Mapping) or not values:
            raise JointControlError("Joint command must be a non-empty mapping")

        validated = self.validate_values(values, clamp=clamp)
        self.apply_validated_values(validated)

    def validate_values(self, values: Mapping[str, float], *, clamp: bool = False) -> dict[str, float]:
        """Validate a complete batch without changing Blender state."""
        if not isinstance(values, Mapping) or not values:
            raise JointControlError("Joint command must be a non-empty mapping")
        return {
            name: self._validated_value(name, value, clamp)
            for name, value in values.items()
        }

    def apply_validated_values(self, validated: Mapping[str, float]) -> None:
        next_active = self._values.copy()
        next_active.update(validated)
        expanded = dict(validated)

        def resolve(name: str, trail: tuple[str, ...] = ()) -> float:
            if name in next_active:
                return next_active[name]
            if name in trail:
                raise JointControlError(f"Mimic cycle detected: {' -> '.join((*trail, name))}")
            spec = self.all_joints[name]
            if spec.get("control_mode") != "mimic":
                raise JointControlError(f"Mimic source is not movable: {name}")
            source = spec["mimic_source"]
            return (
                float(spec.get("multiplier", 1.0)) * resolve(source, (*trail, name))
                + float(spec.get("offset", 0.0))
            )

        for name, spec in self.all_joints.items():
            if spec.get("control_mode") == "mimic":
                expanded[name] = resolve(name)
        joint_specs = {name: self.all_joints[name] for name in expanded}
        self.interface.set_joint_values(expanded, joint_specs)
        self._values = next_active

    def apply_command(self, command: Mapping[str, object], *, clamp: bool = False) -> None:
        """Apply the canonical Behavior joint shape."""
        if not isinstance(command, Mapping) or not isinstance(command.get("joints"), Mapping):
            raise JointControlError("Command must contain a joints object")
        self.set_joint_values(command["joints"], clamp=clamp)

    def get_joint_value(self, joint_name: str) -> float:
        if joint_name not in self.joints:
            raise UnknownJointError(f"Unknown controllable joint: {joint_name}")
        return self._values[joint_name]

    def get_joint_values(self) -> dict[str, float]:
        """Return every current absolute target in Robot Description order."""
        return self._values.copy()

    def reset_joint(self, joint_name: str) -> None:
        if joint_name not in self.joints:
            raise UnknownJointError(f"Unknown controllable joint: {joint_name}")
        self.set_joint_value(joint_name, self.joints[joint_name]["default"])

    def reset_all_joints(self) -> None:
        self.set_joint_values(
            {name: joint["default"] for name, joint in self.joints.items()}
        )


def create_blender_controller(
    description_path: Path = DEFAULT_DESCRIPTION_PATH,
) -> JointController:
    """Create the default controller inside Blender's Python environment."""
    try:
        from blender_interface import BlenderInterface
    except ImportError:  # Support importing as controller.joint_controller.
        from controller.blender_interface import BlenderInterface
    return JointController(BlenderInterface(), description_path)
