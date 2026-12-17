#!/usr/bin/env bash
# One paired round through the original benchmark's Codex Responses gateway.
set -euo pipefail
if [[ $# != 1 || ! $1 =~ ^[123]$ ]]; then
    echo "Usage: bash scripts/run_parity.sh <round: 1|2|3>" >&2
    exit 2
fi
: "${BFB_ROOT:?Set BFB_ROOT to the upstream checkout}"
: "${PREFIX:?Set a fresh experiment prefix}"
original=$(realpath -e "${ORIGINAL:?Set ORIGINAL to the original parity tasks}")
adapted=$(realpath -e "${ADAPTED:?Set ADAPTED to the adapter parity tasks}")
cd "$BFB_ROOT"

# TASKS="" selects the entire directory. Check both before starting either job.
for dataset in "$original" "$adapted"; do
    tasks=("$dataset"/*/task.toml)
    if (( ${#tasks[@]} != 10 )); then
        echo "Expected exactly 10 parity tasks in $dataset" >&2
        exit 1
    fi
done
for id in {000..090..10}; do
    if [[ ! -f "$original/ict_$id/task.toml" || ! -f "$adapted/easy-ict-$id/task.toml" ]]; then
        echo "Missing parity pair for ict_$id" >&2
        exit 1
    fi
done

export AGENTS=codex MODEL=deepseek-v41-flash PROFILE=deepseek-v41-flash TASKS=""
export MAX_MODEL_LEN=131072 CODEX_COMPACT_LIMIT=64000 AGENT_TIMEOUT_MULTIPLIER=1
DATASET="$original" JOB_NAME="$PREFIX-o$1" bash scripts/run_agents.sh
DATASET="$adapted" JOB_NAME="$PREFIX-h$1" bash scripts/run_agents.sh
