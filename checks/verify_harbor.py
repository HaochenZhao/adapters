"""Check a completed Harbor Oracle job. Export only IDs, checksums and numeric scores."""

import argparse
import hashlib
import json
import tomllib
from importlib.metadata import version
from pathlib import Path


def require(value, message):
    if not value:
        raise ValueError(message)


def verify(job, datasets):
    expected = {}
    for dataset in datasets:
        task_file = dataset / "task.toml"
        for path in [task_file] if task_file.is_file() else dataset.glob("*/task.toml"):
            config = tomllib.loads(path.read_text())
            name = config["task"]["name"]
            require(name not in expected, f"Duplicate task {name}")
            expected[name] = (config["metadata"]["split"], path.parent)
    require(expected, "No tasks found")
    summary = json.loads((job / "result.json").read_text())
    stats = summary["stats"]
    require(summary["finished_at"], "Unfinished job")
    require(summary["n_total_trials"] == len(expected), "Unexpected trial count")
    require(stats["n_completed_trials"] == len(expected), "Incomplete coverage")
    require(not stats["n_errored_trials"], "Job contains trial errors")
    rows = {}
    for path in sorted(job.glob("*/result.json")):
        trial = json.loads(path.read_text())
        name = trial["task_name"]
        require(
            name in expected and name not in rows, f"Unexpected or duplicate: {name}"
        )
        split, task = expected[name]
        require(trial["agent_info"]["name"] == "oracle", name)
        require(trial["finished_at"] and not trial["exception_info"], name)
        require(trial["config"]["environment"]["type"] == "podman", name)
        require(trial["verifier_environment_mode"] == "separate", name)
        scores = trial["verifier_result"]["rewards"]
        logs = path.parent / "verifier"
        report = json.loads((logs / "report.json").read_text())
        require(scores == json.loads((logs / "reward.json").read_text()), name)
        oracle_sha = hashlib.sha256(
            (task / "solution/solution.py").read_bytes()
        ).hexdigest()
        require(report["submission_sha256"] == oracle_sha, f"Artifact mismatch: {name}")
        require(
            report["status"] == "scored"
            and report["replay"]["success"]
            and report["hidden_views"]["success"]
            and len(report["hidden_views"]["renders"]) == 10
            and len(list((logs / "hidden_views/novel_views").glob("view_*.png"))) == 10,
            f"Incomplete replay or hidden views: {name}",
        )
        require(report["replay"]["blender_version"].startswith("5.2.1"), name)
        require(
            scores["reward"] == scores["f02"] == scores["replay_success"] == 1, name
        )
        if split == "easy":
            require("init_f005" in scores and report["init_replay"]["success"], name)
        rows[name] = {
            "split": split,
            "checksum": trial["task_checksum"],
            **{k: scores[k] for k in ("reward", "f005", "f02", "hidden_iou")},
        }
        if split == "easy":
            rows[name]["init_f005"] = scores["init_f005"]
    require(rows.keys() == expected.keys(), "Some trial results are missing")
    return {
        "job": job.name,
        "started_at": summary["started_at"],
        "finished_at": summary["finished_at"],
        "harbor": version("harbor"),
        "agent": "oracle",
        "environment": "podman",
        "verifier": "separate",
        "retries": stats["n_retries"],
        "errors": stats["n_errored_trials"],
        "trials": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path)
    parser.add_argument("datasets", type=Path, nargs="+")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = verify(args.job, args.datasets)
    rows = list(result["trials"].values())
    print(f"BlenderFaceBench v1.2 | Harbor {result['harbor']} | Podman | Oracle")
    print(f"Job: {args.job.name}    Finished: {result['finished_at']}")
    print(
        "Verified separate grader, submitted script SHA256, Blender 5.2.1 and 10 hidden views per task."
    )
    for split in ("default", "easy"):
        group = [r for r in rows if r["split"] == split]
        if group:
            print(
                f"{split:8} {len(group):3} / {len(group):3}   min reward = {min(r['reward'] for r in group):.6f}"
                f"   min f005 = {min(r['f005'] for r in group):.8f}"
                f"   min hidden IoU = {min(r['hidden_iou'] for r in group):.6f}"
            )
    print(f"PASS: {len(rows)}/{len(rows)} trials, 100% reward, zero trial errors, {result['retries']} retries")
    if args.output:
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
