"""Single authoritative editing session for one authored motion project."""

from __future__ import annotations

from dataclasses import replace

from motion.motion_model import MotionProject, MotionSegment, PoseNode
from motion.motion_validator import (
    MotionAuthoringValidationError,
    calculate_duration_us,
    validate_motion_project,
    validate_pose_values,
)
from motion.robot_pose_adapter import RobotPoseAdapter


class AuthoringSessionError(ValueError):
    """Raised for invalid editing operations."""


class AuthoringSession:
    """Own the current MotionProject and coordinate complete robot poses."""

    def __init__(self, robot: RobotPoseAdapter) -> None:
        self.robot = robot
        self._project: MotionProject | None = None
        self.source_path = None

    def _require_robot(self) -> None:  ##确认存在robot 可以开始动作
        if not self.robot.is_ready():
            raise AuthoringSessionError("Robot is not loaded or ready")

    def get_project(self) -> MotionProject:
        if self._project is None:
            raise AuthoringSessionError("Create or load a Motion Project first")
        return self._project

    def new_motion(self, name: str) -> MotionProject:   ##创建新的动作工程 记录当前机器人ID profile hash 关节顺序
        self._require_robot()
        if not isinstance(name, str) or not name.strip():
            raise AuthoringSessionError("Motion name must be non-empty")
        self._project = MotionProject(
            motion_id=name.strip(),
            robot_id=self.robot.get_robot_id(),
            robot_profile_hash=self.robot.get_robot_profile_hash(),
            joint_order=self.robot.get_joint_order(),
        )
        self.source_path = None
        return self._project

    def replace_project(self, project: MotionProject) -> None:
        self._require_robot()
        validate_motion_project(project, self.robot)
        self._project = project

    def _pose(self, pose_id: str) -> PoseNode:
        pose = self.get_project().pose_by_id(pose_id)
        if pose is None:
            raise AuthoringSessionError(f"Pose not found: {pose_id}")
        return pose

    def capture_pose(self, name: str, stop: bool) -> PoseNode:  ##生成一个完整的pose节点 记录当前机器人关节位置
        project = self.get_project()
        self._require_robot()
        if not isinstance(name, str) or not name.strip():
            raise AuthoringSessionError("Pose name must be non-empty")
        name = name.strip()
        if any(pose.name == name for pose in project.poses):
            raise AuthoringSessionError(f"Pose name already exists: {name}")
        values = validate_pose_values(
            self.robot.get_current_joint_positions(), project.joint_order, self.robot
        )
        pose = PoseNode(pose_id=name, name=name, stop=bool(stop), joints=values)
        project.poses.append(pose)
        return pose

    ###posenode 数据结构 在class里面定义 是静态的没有持续时间

    def load_pose(self, pose_id: str) -> None:  ###send the pose to robot
        pose = self._pose(pose_id)
        self.robot.set_joint_positions(pose.joints)

    def update_pose(self, pose_id: str, *, stop: bool | None = None) -> PoseNode:
        project = self.get_project()
        pose = self._pose(pose_id)
        values = validate_pose_values(
            self.robot.get_current_joint_positions(), project.joint_order, self.robot
        )
        pose.joints = values
        if stop is not None:
            pose.stop = bool(stop)
        return pose

    def delete_pose(self, pose_id: str) -> None:
        project = self.get_project()
        self._pose(pose_id)
        for segment in project.timeline:
            if pose_id in vars(segment).values():
                raise AuthoringSessionError(f"Pose {pose_id} is referenced by the Timeline")
        project.poses[:] = [pose for pose in project.poses if pose.pose_id != pose_id]

    def move_pose(self, pose_id: str, direction: int) -> None:
        project = self.get_project()
        index = next((i for i, pose in enumerate(project.poses) if pose.pose_id == pose_id), -1)
        if index < 0:
            raise AuthoringSessionError(f"Pose not found: {pose_id}")
        target = index + (-1 if direction < 0 else 1)
        if 0 <= target < len(project.poses):
            project.poses[index], project.poses[target] = project.poses[target], project.poses[index]

    def _validate_segment_references(self, segment: MotionSegment) -> None:
        project = self.get_project()
        pose_ids = {pose.pose_id for pose in project.poses}
        references = []
        for field_name in ("from_pose", "to_pose", "pose", "pose_a", "pose_b"):
            if hasattr(segment, field_name):
                references.append(getattr(segment, field_name))
        missing = [reference for reference in references if reference not in pose_ids]
        if missing:
            raise AuthoringSessionError(f"Segment references missing Pose IDs: {missing}")

    def add_segment(self, segment: MotionSegment) -> MotionSegment:
        self._validate_segment_references(segment)
        project = self.get_project()
        if project.segment_by_id(segment.segment_id):
            raise AuthoringSessionError(f"Segment ID already exists: {segment.segment_id}")
        project.timeline.append(segment)
        return segment

    def update_segment(self, segment_id: str, segment: MotionSegment) -> MotionSegment:
        self._validate_segment_references(segment)
        project = self.get_project()
        index = next((i for i, item in enumerate(project.timeline) if item.segment_id == segment_id), -1)
        if index < 0:
            raise AuthoringSessionError(f"Segment not found: {segment_id}")
        updated = replace(segment, segment_id=segment_id)
        project.timeline[index] = updated
        return updated

    def delete_segment(self, segment_id: str) -> None:
        project = self.get_project()
        if project.segment_by_id(segment_id) is None:
            raise AuthoringSessionError(f"Segment not found: {segment_id}")
        project.timeline[:] = [item for item in project.timeline if item.segment_id != segment_id]

    def move_segment(self, segment_id: str, direction: int) -> None:
        project = self.get_project()
        index = next((i for i, item in enumerate(project.timeline) if item.segment_id == segment_id), -1)
        if index < 0:
            raise AuthoringSessionError(f"Segment not found: {segment_id}")
        target = index + (-1 if direction < 0 else 1)
        if 0 <= target < len(project.timeline):
            project.timeline[index], project.timeline[target] = project.timeline[target], project.timeline[index]

    def calculate_duration_us(self) -> int:
        return calculate_duration_us(self.get_project())

    def validate(self) -> int:
        try:
            return validate_motion_project(self.get_project(), self.robot)
        except MotionAuthoringValidationError:
            raise
