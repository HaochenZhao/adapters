#!/bin/bash
set -euo pipefail

# Harbor reads reward.json directly, preserving F-scores and hidden-view IoU.
python3 /opt/bfb/grade.py --tests /tests --submission /app/submission/solution.py --logs /logs/verifier
python3 - <<'PY'
import json
from pathlib import Path

logs = Path("/logs/verifier")
report = json.loads((logs / "report.json").read_text())
if report["status"] == "grader_error":
    raise SystemExit("BlenderFaceBench grader failed; see report.json")
PY