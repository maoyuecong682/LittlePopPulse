"""Robot-control adapter used by Motion Authoring without importing Blender."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Mapping, Protocol

if TYPE_CHECKING:
    from controller.manual_pose_controller import ManualPoseController


@dataclass(frozen=True)
class JointPositionLimit:
    lower: float
    upper: float
    position_limited: bool = True


class RobotPoseAdapter(Protocol):###接口协议 是authoringsession中依赖接口
    """Minimal robot contract required by :class:`AuthoringSession`."""

    def is_ready(self) -> bool: ...
    def get_current_joint_positions(self) -> dict[str, float]: ...
    def set_joint_positions(self, values: Mapping[str, float]) -> None: ...
    def get_joint_order(self) -> list[str]: ...
    def get_joint_limits(self) -> dict[str, JointPositionLimit]: ...
    def get_robot_id(self) -> str: ...
    def get_robot_profile_hash(self) -> str: ...


class ManualPoseRobotAdapter:
    """Expose an existing ManualPoseController as an authoring robot."""

    def __init__(self, controller: "ManualPoseController") -> None:
        self.controller = controller

    def is_ready(self) -> bool:  ###是否准备好了做动作的创作？？？
        try:
            values = self.get_current_joint_positions()
            return set(values) == set(self.get_joint_order()) and bool(values)
        except (KeyError, TypeError, ValueError):
            return False

    def get_current_joint_positions(self) -> dict[str, float]:
        """Return every current absolute target in Robot Description order.读取机器人全部关节值"""
        return self.controller.joint_controller.get_joint_values()

    def set_joint_positions(self, values: Mapping[str, float]) -> None:###完整pose恢复到机器人
        """Atomically validate and apply one complete robot pose."""
        if set(values) != set(self.get_joint_order()):
            raise ValueError("Joint positions must exactly match the current robot")
        self.controller.set_joint_values(values, clamp=False)

    def get_joint_order(self) -> list[str]:
        return list(self.controller.joint_controller.active_joint_list)

    def get_joint_limits(self) -> dict[str, JointPositionLimit]:
        result = {}
        for name, spec in self.controller.joint_controller.joints.items():
            limits = spec["limits"]
            result[name] = JointPositionLimit(
                lower=float(limits["lower"]),
                upper=float(limits["upper"]),
                position_limited=bool(spec.get("position_limited", True)),
            )
        return result

    def get_robot_id(self) -> str:
        return self.controller.robot_id

    def get_robot_profile_hash(self) -> str:
        build = self.controller.joint_controller.description.get("_build")
        value = build.get("urdf_sha256") if isinstance(build, dict) else None
        if not isinstance(value, str) or not value:
            raise ValueError("Robot Description is missing _build.urdf_sha256")
        return value
