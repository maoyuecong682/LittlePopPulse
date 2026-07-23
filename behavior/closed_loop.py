"""File-based command/status closed loop for compiled motion playback."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from behavior.motion_player import MotionPlayer
from behavior.status_writer import StatusWriter


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_COMMAND_PATH = PROJECT_ROOT / "runtime/node_command.json"
DEFAULT_STATUS_PATH = PROJECT_ROOT / "runtime/node_status.json"


class ClosedLoopProtocolError(ValueError):
    """Raised when a node command does not follow protocol version 1."""


class ClosedLoopNode:
    """Accept exactly-once command IDs and publish latest execution status."""

    def __init__(
        self,
        joint_controller,
        motion_dir: Path,
        *,
        command_path: Path = DEFAULT_COMMAND_PATH,
        status_path: Path = DEFAULT_STATUS_PATH,
        clock=None,
    ) -> None:
        self.command_path = Path(command_path)
        self.status_writer = StatusWriter(status_path)
        options = {} if clock is None else {"clock": clock}
        self.player = MotionPlayer(
            joint_controller,
            motion_dir,
            self.status_writer.write,
            **options,
        )
        self._last_revision: str | None = None
        self._seen_command_ids: set[str] = set()

    @staticmethod
    def _command_id(document: object) -> str:
        if not isinstance(document, dict):
            raise ClosedLoopProtocolError("Command must be a JSON object")
        if document.get("protocol_version") != 1:
            raise ClosedLoopProtocolError("protocol_version must be 1")
        command_id = document.get("command_id")
        if not isinstance(command_id, str) or not command_id.strip():
            raise ClosedLoopProtocolError("command_id must be a non-empty string")
        return command_id

    def _execute(self, document: dict, command_id: str) -> None:
        command_type = document.get("type")
        if command_type == "motion.play":
            allowed = {
                "protocol_version",
                "command_id",
                "type",
                "motion_id",
                "loop",
                "playback_rate",
            }
            unknown = set(document) - allowed
            if unknown:
                raise ClosedLoopProtocolError(f"Unknown motion.play fields: {sorted(unknown)}")
            prepared = self.player.prepare(
                document.get("motion_id"),
                document.get("loop", False),
                document.get("playback_rate", 1.0),
            )
            self.player.start(prepared, command_id)
        elif command_type == "motion.stop":
            allowed = {"protocol_version", "command_id", "type"}
            unknown = set(document) - allowed
            if unknown:
                raise ClosedLoopProtocolError(f"Unknown motion.stop fields: {sorted(unknown)}")
            self.player.stop(command_id)
        else:
            raise ClosedLoopProtocolError(f"Unsupported command type: {command_type!r}")

    def poll(self) -> bool:
        content = self.command_path.read_bytes()
        revision = hashlib.sha256(content).hexdigest()
        if revision == self._last_revision:
            return False
        command_id = None
        document = None
        try:
            document = json.loads(content.decode("utf-8"))
            command_id = self._command_id(document)
            if command_id in self._seen_command_ids:
                self.status_writer.write(
                    {
                        "command_id": command_id,
                        "type": document.get("type"),
                        "status": "duplicate",
                        "error": "command_id has already been processed",
                    }
                )
                self._last_revision = revision
                return False
            self._execute(document, command_id)
            self._seen_command_ids.add(command_id)
            self._last_revision = revision
            return True
        except Exception as error:
            self.status_writer.write(
                {
                    "command_id": command_id,
                    "type": document.get("type") if isinstance(document, dict) else None,
                    "status": "failed",
                    "error": str(error),
                }
            )
            if command_id is not None:
                self._seen_command_ids.add(command_id)
            self._last_revision = revision
            return False

    def tick(self) -> bool:
        return self.player.tick()

    def register_timer(self, timer_register, *, interval: float = 0.01) -> None:
        if interval <= 0:
            raise ValueError("Polling interval must be positive")

        def tick():
            try:
                self.poll()
            except FileNotFoundError:
                pass
            self.player.tick()
            return interval

        timer_register(tick, first_interval=interval)
        self.status_writer.write(
            {
                "command_id": None,
                "type": "node.lifecycle",
                "status": "ready",
            }
        )
