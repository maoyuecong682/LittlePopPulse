"""Versioned deterministic trajectory binary writer, reader, and verifier."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import zlib

from compiler.compiler_model import MotionCompileError, canonical_json_bytes
from compiler.quantization import ROUNDING_RULE, ROUNDING_RULE_ID, SCALE


MAGIC = b"LBTRJ001"
FORMAT_VERSION = 1
PREFIX = struct.Struct("<8sHI")
U32 = struct.Struct("<I")
CHECKSUM_SIZE = 32


def write_trajectory_binary(
    path: str | Path,
    *,
    model: dict,
    samples: list[dict],
    sample_rate_hz: int,
    time_step_us: int,
    trajectory_model_hash: str,
) -> str:
    header = {
        "format_version": FORMAT_VERSION,
        "robot_id": model["robot_id"],
        "robot_profile_hash": model["robot_profile_hash"],
        "source_motion_hash": model["source_motion_hash"],
        "trajectory_model_hash": trajectory_model_hash,
        "sample_rate_hz": sample_rate_hz,
        "time_step_us": time_step_us,
        "joint_count": len(model["joint_order"]),
        "joint_order": model["joint_order"],
        "sample_count": len(samples),
        "duration_us": model["duration_us"],
        "position_scale": SCALE,
        "velocity_scale": SCALE,
        "rounding_rule_id": ROUNDING_RULE_ID,
        "rounding_rule": ROUNDING_RULE,
        "sample_layout": "time_us:uint64,positions:int32[joints],velocities:int32[joints]",
    }
    header_bytes = canonical_json_bytes(header)
    record = struct.Struct("<Q" + "i" * (2 * header["joint_count"]))
    payload = b"".join(
        record.pack(sample["time_us"], *sample["positions"], *sample["velocities"])
        for sample in samples
    )
    body = PREFIX.pack(MAGIC, FORMAT_VERSION, len(header_bytes)) + header_bytes + payload
    crc = U32.pack(zlib.crc32(body) & 0xFFFFFFFF)
    without_sha = body + crc
    digest = hashlib.sha256(without_sha).digest()
    rendered = without_sha + digest
    Path(path).write_bytes(rendered)
    return hashlib.sha256(rendered).hexdigest()


def read_trajectory_binary(path: str | Path) -> dict:
    try:
        data = Path(path).read_bytes()
    except OSError as error:
        raise MotionCompileError(f"Cannot read trajectory binary: {error}") from error
    if len(data) < PREFIX.size + U32.size + CHECKSUM_SIZE:
        raise MotionCompileError("Trajectory binary is truncated")
    magic, version, header_length = PREFIX.unpack_from(data)
    if magic != MAGIC or version != FORMAT_VERSION:
        raise MotionCompileError("Unsupported trajectory binary format")
    header_start, header_end = PREFIX.size, PREFIX.size + header_length
    try:
        header = json.loads(data[header_start:header_end].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise MotionCompileError("Invalid trajectory binary header") from error
    count, joints = header.get("sample_count"), header.get("joint_count")
    if not isinstance(count, int) or not isinstance(joints, int):
        raise MotionCompileError("Invalid sample/joint count")
    if header.get("joint_count") != len(header.get("joint_order", [])):
        raise MotionCompileError("Joint order/count mismatch")
    record = struct.Struct("<Q" + "i" * (2 * joints))
    payload_end = header_end + record.size * count
    if payload_end + U32.size + CHECKSUM_SIZE != len(data):
        raise MotionCompileError("Trajectory sample count or file length mismatch")
    samples = []
    for offset in range(header_end, payload_end, record.size):
        values = record.unpack_from(data, offset)
        samples.append(
            {
                "time_us": values[0],
                "positions": list(values[1:1 + joints]),
                "velocities": list(values[1 + joints:]),
            }
        )
    return {
        "header": header,
        "samples": samples,
        "_data": data,
        "_payload_end": payload_end,
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def verify_trajectory_binary(
    path: str | Path, *, robot_profile_hash: str | None = None,
    joint_order: list[str] | tuple[str, ...] | None = None,
) -> dict:
    result = read_trajectory_binary(path)
    data, payload_end = result["_data"], result["_payload_end"]
    expected_crc = U32.unpack_from(data, payload_end)[0]
    if zlib.crc32(data[:payload_end]) & 0xFFFFFFFF != expected_crc:
        raise MotionCompileError("Trajectory CRC32 mismatch")
    expected_sha = data[-CHECKSUM_SIZE:]
    if hashlib.sha256(data[:-CHECKSUM_SIZE]).digest() != expected_sha:
        raise MotionCompileError("Trajectory internal SHA-256 mismatch")
    header, samples = result["header"], result["samples"]
    if robot_profile_hash is not None and header["robot_profile_hash"] != robot_profile_hash:
        raise MotionCompileError("Trajectory Robot Profile hash mismatch")
    if joint_order is not None and header["joint_order"] != list(joint_order):
        raise MotionCompileError("Trajectory joint order mismatch")
    if not samples or samples[0]["time_us"] != 0 or samples[-1]["time_us"] != header["duration_us"]:
        raise MotionCompileError("Trajectory sample time coverage mismatch")
    result.pop("_data")
    result.pop("_payload_end")
    return result
