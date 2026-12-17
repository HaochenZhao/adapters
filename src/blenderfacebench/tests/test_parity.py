"""Synthetic unit fixtures for parsing and statistics, never benchmark results."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.compare_parity import METRICS, PARITY_IDS, compare


class LauncherTests(unittest.TestCase):
    def test_codex_pair_and_incomplete_subset(self):
        launcher = Path(__file__).resolve().parents[1] / "scripts/run_parity.sh"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir()
            (root / "scripts/run_agents.sh").write_text(
                'echo "$AGENTS $PROFILE $MODEL $JOB_NAME $DATASET [$TASKS]"\n'
            )
            original, adapted = root / "original", root / "adapted"
            for sample in PARITY_IDS:
                for task in (
                    original / sample,
                    adapted / ("easy-" + sample.replace("_", "-")),
                ):
                    task.mkdir(parents=True)
                    (task / "task.toml").touch()
            env = dict(
                os.environ,
                BFB_ROOT=tmp,
                PREFIX="test",
                ORIGINAL=str(original),
                ADAPTED=str(adapted),
                PROFILE="unrelated",
                TASKS="smoke",
            )
            command = ["bash", str(launcher), "2"]
            pair = subprocess.run(
                command, env=env, capture_output=True, text=True, check=True
            )
            self.assertEqual(
                pair.stdout.splitlines(),
                [
                    f"codex deepseek-v41-flash deepseek-v41-flash test-o2 {original} []",
                    f"codex deepseek-v41-flash deepseek-v41-flash test-h2 {adapted} []",
                ],
            )
            (adapted / "easy-ict-090/task.toml").unlink()
            failed = subprocess.run(
                command, env=env, capture_output=True, text=True, check=False
            )
            self.assertNotEqual(failed.returncode, 0)
            self.assertEqual(failed.stdout, "")


class ParityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.jobs = [Path(tmp.name) / str(i) for i in range(4)]
        for index, job in enumerate(self.jobs):
            for sample in PARITY_IDS:
                name = sample if index < 2 else "easy-" + sample.replace("_", "-")
                directory = job / sample
                directory.mkdir(parents=True)
                trial = {
                    "task_name": "blenderfacebench/" + name,
                    "agent_info": {"name": "test", "model_info": {"name": "fixture"}},
                    "finished_at": "2000-01-01T00:00:00Z",
                    "verifier_result": {
                        "rewards": {"init_f005": 0, **dict.fromkeys(METRICS, index / 4)}
                    },
                }
                (directory / "result.json").write_text(json.dumps(trial))

    def test_pairing_and_stats(self):
        result = compare(self.jobs[:2], self.jobs[2:])["f005"]
        self.assertEqual(result["original"]["runs"], [0, 0.25])
        self.assertAlmostEqual(result["original"]["sem"], 0.125)
        self.assertEqual(result["paired_run_mse"], 0.25)
        self.assertFalse(result["ranges_overlap"])

    def test_reused_job_or_missing_trial_rejected(self):
        with self.assertRaisesRegex(ValueError, "different job"):
            compare(self.jobs[:2], self.jobs[:2])
        (self.jobs[0] / PARITY_IDS[0] / "result.json").unlink()
        with self.assertRaisesRegex(ValueError, "Expected all"):
            compare(self.jobs[:2], self.jobs[2:])
