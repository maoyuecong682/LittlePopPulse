"""Minimal LittlePopPulse authoring controls for Blender's 3D View sidebar."""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import re

import bpy


_controller = None
_motion_path: Path | None = None
_document: dict | None = None
_updating = False
_joint_names: list[str] = []


def _pose_items(_self, _context):
    if not _document:
        return [("", "无可编辑姿势", "")]
    return [
        (pose_id, item.get("name", pose_id), pose_id)
        for pose_id, item in _document["poses"].items()
    ]


def _segment_items(_self, _context):
    if not _document:
        return [("", "无动作段", "")]
    items = []
    for index, segment in enumerate(_document["timeline"]):
        kind = segment["type"]
        if kind == "transition":
            detail = f"{segment['from']} → {segment['to']}"
        elif kind == "hold":
            detail = f"停留 {segment['pose']}"
        else:
            detail = f"{segment['between'][0]} ↔ {segment['between'][1]}"
        items.append((str(index), f"{index + 1}. {kind}: {detail}", segment["id"]))
    return items


def _selected_segment(scene):
    if not _document or not scene.lpp_segment:
        return None
    index = int(scene.lpp_segment)
    timeline = _document["timeline"]
    return timeline[index] if 0 <= index < len(timeline) else None


def _write_document(path: Path, document: dict) -> None:
    rendered = json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    temporary = path.with_suffix(path.suffix + ".tmp")
    try:
        temporary.write_text(rendered, encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _set_status(scene, message: str) -> None:
    scene.lpp_status = message


def _apply_joints(self, context) -> None:
    if _updating or _controller is None:
        return
    if context.screen and context.screen.is_animation_playing:
        bpy.ops.screen.animation_play()
    values = {
        name: getattr(self, f"lpp_joint_{index}")
        for index, name in enumerate(_joint_names)
    }
    try:
        _controller.set_joint_values(values)
        _set_status(self, "姿势已在预览中更新（尚未保存）")
    except Exception as error:
        _set_status(self, str(error))


def _speed_changed(self, _context) -> None:
    _set_status(self, f"预览速度：{self.lpp_speed:.2f}×")


class LPP_OT_load_pose(bpy.types.Operator):
    bl_idname = "lpp.load_pose"
    bl_label = "载入姿势"
    bl_description = "暂停播放并载入选中的源姿势"

    def execute(self, context):
        global _updating
        if not _document or not context.scene.lpp_pose:
            return {"CANCELLED"}
        values = _document["poses"][context.scene.lpp_pose]["joints"]
        if context.screen and context.screen.is_animation_playing:
            bpy.ops.screen.animation_play()
        _updating = True
        try:
            for index, name in enumerate(_joint_names):
                setattr(context.scene, f"lpp_joint_{index}", float(values[name]))
            _controller.set_joint_values(values)
        finally:
            _updating = False
        _set_status(context.scene, f"已载入：{context.scene.lpp_pose}")
        return {"FINISHED"}


class LPP_OT_save_pose(bpy.types.Operator):
    bl_idname = "lpp.save_pose"
    bl_label = "保存姿势到 JSON"
    bl_description = "覆盖当前动作中选中 Pose 的六个关节值"

    def execute(self, context):
        if not _document or _motion_path is None or not context.scene.lpp_pose:
            return {"CANCELLED"}
        pose = _document["poses"][context.scene.lpp_pose]
        pose["joints"] = {
            name: round(float(getattr(context.scene, f"lpp_joint_{index}")), 12)
            for index, name in enumerate(_joint_names)
        }
        try:
            _write_document(_motion_path, _document)
        except Exception as error:
            _set_status(context.scene, f"保存失败：{error}")
            return {"CANCELLED"}
        _set_status(context.scene, f"已保存：{_motion_path.name}；重新打开以编译完整轨迹")
        return {"FINISHED"}


class LPP_OT_duplicate_motion(bpy.types.Operator):
    bl_idname = "lpp.duplicate_motion"
    bl_label = "另存为新动作"
    bl_description = "复制当前动作 JSON，并使用新的动作 ID"

    def execute(self, context):
        global _document, _motion_path
        motion_id = context.scene.lpp_new_motion_id.strip()
        if not re.fullmatch(r"[a-z][a-z0-9_]*", motion_id):
            _set_status(context.scene, "动作 ID 只能使用小写字母、数字和下划线")
            return {"CANCELLED"}
        target = _motion_path.with_name(f"{motion_id}.motion.json")
        if target.exists():
            _set_status(context.scene, f"动作已存在：{target.name}")
            return {"CANCELLED"}
        document = copy.deepcopy(_document)
        document["motion_id"] = motion_id
        try:
            target.write_text(
                json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                encoding="utf-8",
            )
        except Exception as error:
            _set_status(context.scene, f"创建失败：{error}")
            return {"CANCELLED"}
        _document, _motion_path = document, target
        _set_status(context.scene, f"已创建：{target.name}")
        return {"FINISHED"}


class LPP_OT_load_segment(bpy.types.Operator):
    bl_idname = "lpp.load_segment"
    bl_label = "载入动作段"
    bl_description = "读取选中 Timeline 段的剪辑参数"

    def execute(self, context):
        global _updating
        segment = _selected_segment(context.scene)
        if segment is None:
            return {"CANCELLED"}
        _updating = True
        try:
            duration_us = (
                segment["half_cycle_us"]
                if segment["type"] == "repeat"
                else segment["duration_us"]
            )
            context.scene.lpp_segment_duration = duration_us / 1_000_000
            context.scene.lpp_repeat_count = int(segment.get("count", 1))
        finally:
            _updating = False
        _set_status(context.scene, f"已载入动作段：{segment['id']}")
        return {"FINISHED"}


class LPP_OT_save_segment(bpy.types.Operator):
    bl_idname = "lpp.save_segment"
    bl_label = "保存剪辑到 JSON"
    bl_description = "保存选中动作段的时长和重复次数"

    def execute(self, context):
        if _motion_path is None:
            return {"CANCELLED"}
        segment = _selected_segment(context.scene)
        if segment is None:
            return {"CANCELLED"}
        duration_us = max(1, round(context.scene.lpp_segment_duration * 1_000_000))
        if segment["type"] == "repeat":
            segment["half_cycle_us"] = duration_us
            segment["count"] = max(1, int(context.scene.lpp_repeat_count))
        else:
            segment["duration_us"] = duration_us
        try:
            _write_document(_motion_path, _document)
        except Exception as error:
            _set_status(context.scene, f"保存失败：{error}")
            return {"CANCELLED"}
        _set_status(context.scene, f"剪辑已保存：{segment['id']}；重新打开以编译")
        return {"FINISHED"}


class LPP_PT_motion_editor(bpy.types.Panel):
    bl_label = "LittlePopPulse 动作"
    bl_idname = "LPP_PT_motion_editor"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "LittlePopPulse"

    def draw(self, context):
        layout = self.layout
        scene = context.scene

        box = layout.box()
        box.label(text="播放", icon="PLAY")
        box.prop(scene, "lpp_speed", text="速度")
        row = box.row(align=True)
        row.operator("screen.animation_play", text="播放/暂停", icon="PLAY")

        if _document:
            box = layout.box()
            box.label(text=f"动作：{_document['motion_id']}", icon="ACTION")
            box.prop(scene, "lpp_pose", text="姿势")
            box.operator("lpp.load_pose", icon="IMPORT")
            for index, name in enumerate(_joint_names):
                limits = _controller.joints[name]["limits"]
                row = box.row()
                row.prop(scene, f"lpp_joint_{index}", text=name, slider=True)
                row.label(
                    text=(
                        f"{math.degrees(float(limits['lower'])):.0f}°"
                        f"…{math.degrees(float(limits['upper'])):.0f}°"
                    )
                )
            box.operator("lpp.save_pose", icon="FILE_TICK")

            box = layout.box()
            box.label(text="动作剪辑", icon="SEQ_SEQUENCER")
            box.prop(scene, "lpp_segment", text="动作段")
            box.operator("lpp.load_segment", icon="IMPORT")
            segment = _selected_segment(scene)
            if segment:
                box.label(text=f"类型：{segment['type']}")
                if segment["type"] == "transition":
                    box.label(text=f"{segment['from']} → {segment['to']}")
                elif segment["type"] == "hold":
                    box.label(text=f"停留：{segment['pose']}")
                else:
                    box.label(
                        text=f"{segment['between'][0]} ↔ {segment['between'][1]}"
                    )
                box.prop(scene, "lpp_segment_duration", text="单段时长", slider=True)
                if segment["type"] == "repeat":
                    box.prop(scene, "lpp_repeat_count", text="重复次数", slider=True)
                box.operator("lpp.save_segment", icon="FILE_TICK")

            box = layout.box()
            box.label(text="新动作", icon="ADD")
            box.prop(scene, "lpp_new_motion_id", text="动作 ID")
            box.operator("lpp.duplicate_motion", icon="DUPLICATE")
        else:
            layout.label(text="播放列表模式：姿势编辑已关闭", icon="INFO")

        layout.separator()
        layout.label(text=scene.lpp_status, icon="INFO")


_CLASSES = (
    LPP_OT_load_pose,
    LPP_OT_save_pose,
    LPP_OT_duplicate_motion,
    LPP_OT_load_segment,
    LPP_OT_save_segment,
    LPP_PT_motion_editor,
)


def register(controller, motion_path: Path | None) -> None:
    global _controller, _motion_path, _document, _joint_names
    _controller = controller
    _motion_path = motion_path
    _document = (
        json.loads(motion_path.read_text(encoding="utf-8"))
        if motion_path is not None
        else None
    )
    _joint_names = list(controller.joints)

    for cls in _CLASSES:
        if not hasattr(bpy.types, cls.__name__):
            bpy.utils.register_class(cls)

    bpy.types.Scene.lpp_speed = bpy.props.FloatProperty(
        name="速度",
        default=1.0,
        min=0.1,
        max=3.0,
        soft_min=0.25,
        soft_max=2.0,
        step=5,
        precision=2,
        update=_speed_changed,
    )
    bpy.types.Scene.lpp_pose = bpy.props.EnumProperty(name="姿势", items=_pose_items)
    bpy.types.Scene.lpp_segment = bpy.props.EnumProperty(
        name="动作段", items=_segment_items
    )
    bpy.types.Scene.lpp_segment_duration = bpy.props.FloatProperty(
        name="时长",
        description="Transition/Hold 的总时长，Repeat 的单个半周期时长",
        default=0.5,
        min=0.02,
        max=10.0,
        soft_min=0.05,
        soft_max=3.0,
        step=5,
        precision=3,
        subtype="TIME",
        unit="TIME_ABSOLUTE",
    )
    bpy.types.Scene.lpp_repeat_count = bpy.props.IntProperty(
        name="重复次数", default=1, min=1, max=20
    )
    bpy.types.Scene.lpp_new_motion_id = bpy.props.StringProperty(name="新动作 ID")
    bpy.types.Scene.lpp_status = bpy.props.StringProperty(
        name="状态", default="准备就绪"
    )
    for index, name in enumerate(_joint_names):
        limits = controller.joints[name]["limits"]
        setattr(
            bpy.types.Scene,
            f"lpp_joint_{index}",
            bpy.props.FloatProperty(
                name=name,
                default=float(controller.joints[name]["default"]),
                min=float(limits["lower"]),
                max=float(limits["upper"]),
                precision=3,
                subtype="ANGLE",
                update=_apply_joints,
            ),
        )

    if _document:
        first_pose = next(iter(_document["poses"]))
        bpy.context.scene.lpp_pose = first_pose
        bpy.ops.lpp.load_pose()
        if _document["timeline"]:
            bpy.context.scene.lpp_segment = "0"
            bpy.ops.lpp.load_segment()
