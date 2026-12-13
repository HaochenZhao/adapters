"""Synthetic unit fixtures for parsing and statistics, never benchmark results."""

import json
import tempfile
import unittest
from pathlib import Path

from scripts.compare_parity import METRICS, PARITY_IDS, compare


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
