"""Tests for file-command to trajectory-execution to status feedback."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from behavior.closed_loop import ClosedLoopNode


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DESCRIPTION_PATH = PROJECT_ROOT / "robot/labubu_10cm_description.json"
MOTION_DIR = PROJECT_ROOT / "compiled/labubu_10cm"


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


class RecordingController:
    def __init__(self) -> None:
        self.description = json.loads(DESCRIPTION_PATH.read_text(encoding="utf-8"))
        self.calls = []

    def apply_validated_values(self, values) -> None:
        self.calls.append(dict(values))


class ClosedLoopNodeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = TemporaryDirectory()
        root = Path(self.temp.name)
        self.command_path = root / "node_command.json"
        self.status_path = root / "node_status.json"
        self.clock = FakeClock()
        self.controller = RecordingController()
        self.node = ClosedLoopNode(
            self.controller,
            MOTION_DIR,
            command_path=self.command_path,
            status_path=self.status_path,
            clock=self.clock,
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write(self, document: dict) -> None:
        self.command_path.write_text(json.dumps(document), encoding="utf-8")

    def status(self) -> dict:
        return json.loads(self.status_path.read_text(encoding="utf-8"))

    def test_play_reaches_running_and_completed_with_command_id(self) -> None:
        self.write(
            {
                "protocol_version": 1,
                "command_id": "play-001",
                "type": "motion.play",
                "motion_id": "sad_slump_and_sigh",
                "loop": False,
                "playback_rate": 1.0,
            }
        )
        self.assertTrue(self.node.poll())
        self.assertEqual(self.status()["status"], "running")
        self.assertEqual(self.status()["command_id"], "play-001")
        self.assertTrue(self.controller.calls)

        duration = self.node.player._active["trajectory"]["header"]["duration_us"]
        self.clock.now += duration / 1_000_000.0 + 0.001
        self.assertTrue(self.node.tick())
        self.assertEqual(self.status()["status"], "completed")
        self.assertEqual(self.status()["progress"], 1.0)
        self.assertFalse(self.node.player.active)

    def test_loop_can_be_stopped_and_reports_stop_completion(self) -> None:
        self.write(
            {
                "protocol_version": 1,
                "command_id": "loop-001",
                "type": "motion.play",
                "motion_id": "cute_shy_wave",
                "loop": True,
                "playback_rate": 0.5,
            }
        )
        self.assertTrue(self.node.poll())
        self.clock.now += 20.0
        self.node.tick()
        self.assertTrue(self.node.player.active)

        self.write(
            {
                "protocol_version": 1,
                "command_id": "stop-001",
                "type": "motion.stop",
            }
        )
        self.assertTrue(self.node.poll())
        status = self.status()
        self.assertEqual(status["status"], "completed")
        self.assertEqual(status["stopped_command_id"], "loop-001")
        self.assertFalse(self.node.player.active)

    def test_duplicate_and_invalid_commands_do_not_execute_twice(self) -> None:
        command = {
            "protocol_version": 1,
            "command_id": "once-001",
            "type": "motion.play",
            "motion_id": "sad_slump_and_sigh",
        }
        self.write(command)
        self.assertTrue(self.node.poll())
        call_count = len(self.controller.calls)
        command["playback_rate"] = 2.0
        self.write(command)
        self.assertFalse(self.node.poll())
        self.assertEqual(self.status()["status"], "duplicate")
        self.assertEqual(len(self.controller.calls), call_count)

        self.write(
            {
                "protocol_version": 1,
                "command_id": "bad-001",
                "type": "motion.play",
                "motion_id": "../escape",
            }
        )
        self.assertFalse(self.node.poll())
        self.assertEqual(self.status()["status"], "failed")

        self.write(
            {
                "protocol_version": 1,
                "command_id": "unsafe-rate-001",
                "type": "motion.play",
                "motion_id": "sad_slump_and_sigh",
                "playback_rate": 1.01,
            }
        )
        self.assertFalse(self.node.poll())
        self.assertIn("limit safety", self.status()["error"])


if __name__ == "__main__":
    unittest.main()
