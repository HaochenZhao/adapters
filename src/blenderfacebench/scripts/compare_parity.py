"""Compare complete, paired Harbor jobs without treating missing trials as zero."""

import argparse
import json
import math
import statistics
from pathlib import Path

from blenderfacebench.adapter import PARITY_IDS

METRICS = ("f005", "f02", "hidden_iou")


def read_job(job: Path, adapted: bool):
    # Upstream aggregate.py expects underscores and would silently group all
    # registry-safe task names into "other". Map the two cohorts explicitly.
    names = {
        "blenderfacebench/" + ("easy-" + s.replace("_", "-") if adapted else s): s
        for s in PARITY_IDS
    }
    scores = {}
    agents = set()
    for file in job.glob("*/result.json"):
        trial = json.loads(file.read_text())
        sample = names.get(trial["task_name"])
        if sample is None or sample in scores:
            raise ValueError(f"Unexpected or duplicate task: {file}")
        agent = trial["agent_info"]
        if not agent.get("model_info") or agent["name"] == "oracle":
            raise ValueError(f"Expected a model trial: {file}")
        agents.add(json.dumps(agent, sort_keys=True))
        rewards = (trial.get("verifier_result") or {}).get("rewards")
        if not trial.get("finished_at") or not rewards or "init_f005" not in rewards:
            raise ValueError(f"Missing completed easy-split verification: {file}")
        if not all(0 <= rewards[m] <= 1 for m in METRICS):
            raise ValueError(f"Invalid reward: {file}")
        scores[sample] = rewards
    if set(scores) != set(PARITY_IDS) or len(agents) != 1:
        raise ValueError(
            f"Expected all {len(PARITY_IDS)} tasks and one agent/model: {job}"
        )
    return agents.pop(), scores


def summarize(runs):
    return {
        "runs": runs,
        "mean": statistics.mean(runs),
        "sem": statistics.stdev(runs) / math.sqrt(len(runs)),
    }


def compare(original, adapted):
    if len(original) != len(adapted) or len(original) < 2:
        raise ValueError("Provide the same number of runs per side, at least two")
    if len({p.resolve() for p in original + adapted}) != len(original + adapted):
        raise ValueError("Each run must use a different job directory")
    jobs = [read_job(p, False) for p in original] + [read_job(p, True) for p in adapted]
    if len({agent for agent, _ in jobs}) != 1:
        raise ValueError("Agent or model differs across runs")
    result = {"agent": json.loads(jobs[0][0]), "tasks": PARITY_IDS}
    n = len(original)
    for metric in METRICS:
        runs = [
            statistics.mean(row[metric] for row in rows.values()) for _, rows in jobs
        ]
        left, right = runs[:n], runs[n:]
        result[metric] = {
            "original": summarize(left),
            "harbor": summarize(right),
            "paired_run_mse": statistics.mean(
                (a - b) ** 2 for a, b in zip(left, right)
            ),
            "ranges_overlap": max(min(left), min(right)) <= min(max(left), max(right)),
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original", type=Path, nargs="+", required=True)
    parser.add_argument("--harbor", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(compare(args.original, args.harbor), indent=2))
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
