"""Atomic status output for the local closed-loop behavior protocol."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import uuid


class StatusWriter:
    """Write one latest-state JSON document atomically."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def write(self, status: dict) -> dict:
        document = {
            "protocol_version": 1,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **status,
        }
        rendered = json.dumps(
            document,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(f".{self.path.name}.{uuid.uuid4().hex}.tmp")
        try:
            temporary.write_text(rendered, encoding="utf-8")
            os.replace(temporary, self.path)
        finally:
            temporary.unlink(missing_ok=True)
        return document
