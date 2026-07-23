"""Load repository paths for the currently selected robot model."""

from __future__ import annotations

import json
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _config_path() -> Path:
    configured = os.environ.get("ROBOT_CONFIG")
    if not configured:
        return PROJECT_ROOT / "configs/robot.json"
    path = Path(configured)
    return path.resolve() if path.is_absolute() else (PROJECT_ROOT / path).resolve()


CONFIG_PATH = _config_path()


def load_robot_config(path: Path = CONFIG_PATH) -> dict[str, object]:
    try:
        config = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise RuntimeError(f"Robot config not found: {path}") from error
    except json.JSONDecodeError as error:
        raise RuntimeError(f"Invalid robot config: {path}: {error}") from error
    required = {"urdf", "description", "scene"}
    if not isinstance(config, dict) or not required <= config.keys():
        raise RuntimeError(f"Robot config must contain {sorted(required)}")
    return config


def project_path(key: str, path: Path = CONFIG_PATH) -> Path:
    value = load_robot_config(path).get(key)
    if not isinstance(value, str) or not value:
        raise RuntimeError(f"Robot config field {key!r} must be a non-empty path")
    result = (PROJECT_ROOT / value).resolve()
    try:
        result.relative_to(PROJECT_ROOT)
    except ValueError as error:
        raise RuntimeError(f"Robot config path escapes the project: {key}={value!r}") from error
    return result
