"""Blender backend for absolute URDF-style joint rotation commands."""

from __future__ import annotations

from typing import Mapping

try:
    import bpy
    from mathutils import Euler, Matrix, Vector
except ImportError as error:  # Give a useful error when launched with system Python.
    raise RuntimeError("blender_interface.py must run inside Blender Python") from error


class BlenderJointError(RuntimeError):
    """Raised when the Blender scene does not match robot_description.json."""


class BlenderInterface:
    """Apply absolute joint values while preserving each link's URDF rest transform."""

    def __init__(self) -> None:
        self._rest_matrices: dict[str, Matrix] = {}

    @staticmethod
    def _rest_matrix(origin: Mapping[str, object]) -> Matrix:
        try:
            xyz = origin["xyz"]
            rpy = origin["rpy"]
            if len(xyz) != 3 or len(rpy) != 3:
                raise ValueError
            return (
                Matrix.Translation(Vector(xyz))
                @ Euler(rpy, "XYZ").to_matrix().to_4x4()
            )
        except (KeyError, TypeError, ValueError) as error:
            raise BlenderJointError(f"Invalid joint origin: {origin!r}") from error

    def _object_and_rest_matrix(self, object_name: str, origin: Mapping[str, object]):
        obj = bpy.data.objects.get(object_name)
        if obj is None:
            raise BlenderJointError(f"Blender object not found: {object_name}")
        if object_name not in self._rest_matrices:
            # The immutable URDF origin in Robot Description is authoritative.
            # Never use the object's current pose as its zero position.
            self._rest_matrices[object_name] = self._rest_matrix(origin)
        return obj, self._rest_matrices[object_name]

    @staticmethod
    def _axis(axis) -> Vector:
        vector = Vector(axis)
        if vector.length == 0:
            raise BlenderJointError(f"Joint axis cannot be zero: {list(axis)}")
        return vector.normalized()

    @classmethod
    def _motion(cls, joint_type: str, value: float, axis) -> Matrix:
        vector = cls._axis(axis)
        if joint_type == "prismatic":
            return Matrix.Translation(vector * value)
        if joint_type in {"revolute", "continuous"}:
            return Matrix.Rotation(value, 4, vector)
        raise BlenderJointError(f"Unsupported scalar joint type: {joint_type}")

    def set_joint_values(
        self,
        values: Mapping[str, float],
        joints: Mapping[str, dict],
    ) -> None:
        prepared = []
        for joint_name, value in values.items():
            spec = joints[joint_name]
            object_name = spec["blender_object"]
            obj, rest_matrix = self._object_and_rest_matrix(object_name, spec["origin"])
            matrix = rest_matrix @ self._motion(spec["type"], value, spec["axis"])
            prepared.append((obj, matrix, joint_name, value))

        # Object lookup and matrix construction finish before scene mutation.
        for obj, matrix, joint_name, value in prepared:
            # Quaternion storage avoids Euler decomposition drift around URDF
            # quarter-turn origins (for example rpy pitch ~= pi/2).
            obj.rotation_mode = "QUATERNION"
            obj.matrix_local = matrix
            obj["joint_target"] = value
            obj["joint_target_name"] = joint_name

        bpy.context.view_layer.update()
