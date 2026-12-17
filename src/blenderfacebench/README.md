# BlenderFaceBench → Harbor Adapter

[Paper](https://arxiv.org/abs/2611.36353) · [Project & editing trajectories](https://blenderfacebench.github.io/) · [Original benchmark](https://github.com/BlenderFaceBench/BlenderFaceBench-Open) · [Dataset v1.2](https://huggingface.co/datasets/VectorZhao/BlenderFaceBench/tree/v1.2)

## Overview

Can a coding agent reconstruct **this particular head** from a single frontal image? In BlenderFaceBench, the agent writes Python for Blender, renders its own reconstruction from different angles, and revises the geometry. The evaluator scores the final 3D surface, not a screenshot or the quality of the code.

This adapter generates **260 Harbor tasks from 130 targets**. The [original builder](https://github.com/BlenderFaceBench/BlenderFaceBench-Open/blob/20d8db469da1b7aff4e9f3b5854f3c92da025d8a/scripts/build_tasks.py) already emits Harbor tasks, but expects locally built Podman images. The adapter packages the same tasks with separate Docker build contexts for the agent and verifier. It keeps the original prompts, reference images, replay code and scoring rules.

**Validation:** the Oracle passed all 260 tasks. Paired model runs have not yet been conducted. To try one task, start with [installation](#installation--prerequisites), then [generate the tasks](#usage-create-task-directories) and [run the Oracle](#run-evaluation--harness).

## What is BlenderFaceBench?

The agent sees one 512 × 512 orthographic clay render and the camera parameters. It has 60 minutes to write `/app/submission/solution.py`, a self-contained `bpy` script. It can inspect new views of **its own output**, but never sees another view of the target. At the deadline, a fresh Blender process replays the script alone, with a 120-second limit and a budget of 500,000 triangles.

The main cohort contains 100 ICT-FaceKit heads. Ten public FaceScape scans, ten FLAME heads and ten MPFB heads test whether the findings transfer across data sources. Each target has two starting conditions:

- **`default`** — build the head from an empty scene.
- **`easy`** — edit a working script that builds the ICT mean face. For ICT targets, the mean excludes the target identity. For other domains, it uses all 100 ICT heads.

The starting point matters. In [Table 3 of the paper](https://arxiv.org/abs/2611.36353), GPT-6 Astra (high) improved mean F@0.5% from **0.229 to 0.321** on the 100 easy ICT tasks, closing about 12% of the remaining gap to a perfect match. In a separate comparison on 20 ICT targets, only 3 of 200 empty-scene trials scored higher against their own target than against other identities on average. These are published results, not measurements from this adapter.

### How to read the scores

The verifier clips the surfaces at the chin plane and samples 100,000 points on each, weighted by triangle area. It computes precision and recall from nearest-point distances in both directions. There is no post-hoc alignment: an otherwise plausible head can lose points for incorrect depth, position or scale.

- **`f005` (paper's primary metric):** F-score at 0.5% of the ground-truth bounding-box diagonal. Use this to compare fine geometric detail with the paper.
- **`reward` = `f02` (Harbor reward):** the upstream F-score at the more forgiving 2% threshold. A perfect reward does not imply a perfect `f005`.
- **`hidden_iou`:** mean silhouette intersection over union across ten held-out viewpoints. This exposes shapes that match only from the front.

`verifier/reward.json` also records `f01`, `f05`, `submitted`, `replay_success` and, for easy tasks, the starting mesh's `init_f*` scores. `verifier/report.json` contains the replay diagnostics and per-view results. The paper's Gain and Identity are derived comparisons, not separate Harbor rewards.

## Adapter Features

- Checks the upstream builder and scoring sources against pinned hashes, then verifies the dataset revision, manifest and required input files before generating tasks.
- Preserves the original `bench-preview` and `bench-check` tools. Rendering uses Blender 5.2.1 on CPU. The agent and offline verifier have separate filesystems; the only submitted artifact is `solution.py`.
- Maps upstream `ict_000` to `blenderfacebench/ict-000` or `blenderfacebench/easy-ict-000`. The split prefix keeps both variants distinct in one Harbor job.
- Supports a reproducible parity subset and a [paired comparison script](scripts/compare_parity.py) that maps both naming schemes back to the same identities.

## Generated Task Structure

For example, `datasets/blenderfacebench-easy/easy-ict-000/` contains:

```text
easy-ict-000/
├── task.toml                  # ID, limits, network policy and artifact transfer
├── instruction.md             # Original prompt, including the easy starting point
├── environment/
│   ├── Dockerfile
│   ├── runtime/               # Blender worker and preview tools
│   ├── reference/view_000.png
│   ├── task.json              # Camera and reconstruction constraints
│   └── submission/solution.py # Editable starting script (easy only)
├── solution/
│   ├── solve.sh
│   └── solution.py            # Oracle only; reconstructs the private target
└── tests/
    ├── Dockerfile
    ├── test.sh
    ├── grade.py               # Original verifier
    ├── blenderfacebench/      # Scoring modules
    ├── runtime/
    ├── task.json
    └── gt/                    # Private target and, on easy, baseline artifacts
```

Only `environment/` is used to build the agent image. **Keep generated directories private**, including the Oracle script.

## Run Evaluation / Harness

Run the following from the **adapters repository root** after generating both splits. The [job config](run_blenderfacebench.yaml) selects the Oracle, Docker and four concurrent trials. The Oracle copies the reference script into the submission path; it does not call a model.

```bash
# One task, then both full splits
harbor run -p datasets/blenderfacebench/ict-000 -a oracle
harbor run -c src/blenderfacebench/run_blenderfacebench.yaml
```

For Podman, add `-e podman` to both commands and ensure `podman compose ls` works. Reduce concurrency with `-n 1` on a smaller host.

**Oracle validation (Harbor 0.24.0, Podman, Blender 5.2.1 LTS).** The `bfb-oracle-v12` job used `--prebuilt-runtime` and passed 130/130 default and 130/130 easy tasks with zero errors and zero retries. Every submission matched its Oracle script's SHA-256 and produced ten hidden views. Minimum `reward` and `hidden_iou` were both 1.0; minimum `f005` was 0.999995 (rounded). This checks the build, artifact transfer and grading pipeline, not model performance.

## Usage: Create Task Directories

From the adapters repository root, with `BFB_ROOT` pointing to the [prepared benchmark checkout](#installation--prerequisites):

```bash
export ADAPTER="$PWD/src/blenderfacebench"
uv run --project "$ADAPTER" --frozen blenderfacebench --split default
uv run --project "$ADAPTER" --frozen blenderfacebench --split easy
```

These commands create `datasets/blenderfacebench/` and `datasets/blenderfacebench-easy/`. To try a subset without touching either full split:

```bash
uv run --project "$ADAPTER" --frozen blenderfacebench \
  --split easy --task-ids ict_000 fs_pub_122 --output-dir "$HOME/bfb-smoke"
```

Use `--limit N` for the first N selected targets, `--data` and `--init-dir` for nonstandard input paths, and `--overwrite` to regenerate matching tasks. `--split parity` selects ten existing easy tasks, not ten additional identities.

## Comparison with Original Benchmark (Parity)

Parity tests whether changing how the tasks are packaged changes an agent's scores. Both builders use Harbor, so the comparison is between the original builder's local Podman images and the adapter's per-task builds.

**Proposed protocol — awaiting approval.** Both sides use the standard Codex CLI `0.162.1` with DeepSeek-V4.1-Flash-1017. The [original harness comparison](https://github.com/BlenderFaceBench/BlenderFaceBench-Open/blob/20d8db469da1b7aff4e9f3b5854f3c92da025d8a/scripts/run_paper.sh) used Codex on Easy ICT20. Neither those trials nor the paper's main ICT100 scores are paired results for this subset.

Both sides use the upstream `AGENTS=codex` launcher. Its `PrebuiltCodex` wrapper uses Harbor's Codex agent with the CLI installed in the task image and a per-trial gateway key. Use the same [DeepSeek gateway profile](https://github.com/BlenderFaceBench/BlenderFaceBench-Open/blob/20d8db469da1b7aff4e9f3b5854f3c92da025d8a/configs/gateway/deepseek-v41-flash.toml) on both sides: Responses API, high reasoning, temperature 0.2, 131,072 context, local compaction at 64,000, 32,768 maximum output tokens, first image plus five most recent images, and 60 minutes per trial.

The subset takes the first ICT identity in each consecutive block of ten (`ict_000`, `ict_010`, …, `ict_090`). It covers 10% of the paper's main cohort and 10/130 of the easy split. It does not test cross-domain or empty-scene performance. Three runs per side would yield 60 trials.

**Input check:** for all ten pairs, the original and adapted builders produced byte-identical prompts, reference images, starting scripts, Oracle scripts and evaluation meshes. This check does not measure agent behavior.

| Agent | Model | Metric | Runs per side | Dataset Size | Original (mean ± SEM) | Harbor (mean ± SEM) |
| --- | --- | --- | --- | --- | --- | --- |
| codex@0.162.1 | DeepSeek-V4.1-Flash-1017 | F@0.5% | 3 planned | 10/130 easy | Not run | Not run |
| codex@0.162.1 | DeepSeek-V4.1-Flash-1017 | F@2% | 3 planned | 10/130 easy | Not run | Not run |
| codex@0.162.1 | DeepSeek-V4.1-Flash-1017 | Hidden IoU | 3 planned | 10/130 easy | Not run | Not run |

Prepare both task sets from the adapters repository root. Use fresh output directories so that earlier runs cannot change the sample.

```bash
export ADAPTER="$PWD/src/blenderfacebench"
export ORIGINAL="$BFB_ROOT/datasets/bfb-original-parity"
export ADAPTED="$PWD/datasets/blenderfacebench-parity"
(
  set -e
  cd "$BFB_ROOT"
  .venv/bin/python scripts/build_tasks.py --data data --init-dir init-mean-face \
    --samples ict_{000..090..10} --out "$ORIGINAL"
)
uv run --project "$ADAPTER" --frozen blenderfacebench --split parity --output-dir "$ADAPTED"
```

The following is a **run plan**, not a record of completed experiments. Use the [upstream Podman setup and gateway](https://github.com/BlenderFaceBench/BlenderFaceBench-Open#quick-start) with the `deepseek-v41-flash` profile. After approval, verify the exact served model ID, image inputs and Responses API on both sides in a separate smoke test. Use a fresh prefix for scored runs; the launcher resumes existing job names. Inspect both jobs before starting the next pair.

```bash
export PREFIX="bfb-codex-$(date +%Y%m%d-%H%M%S)"
bash "$ADAPTER/scripts/run_parity.sh" 1
bash "$ADAPTER/scripts/run_parity.sh" 2
bash "$ADAPTER/scripts/run_parity.sh" 3
uv run --project "$ADAPTER" --frozen python "$ADAPTER/scripts/compare_parity.py" \
  --original "$BFB_ROOT/jobs/$PREFIX-o"{1,2,3} \
  --harbor "$BFB_ROOT/jobs/$PREFIX-h"{1,2,3}
```

For each metric, average the ten task scores within a run, then report the mean and sample standard error across runs. The comparison script also reports paired run MSE and whether the two run-score ranges overlap.

## Notes & Caveats

- **Portability:** by default, each Dockerfile installs its dependencies and checks the Blender download. On Podman hosts where Compose cannot download dependencies, run `uv run --project "$ADAPTER" --frozen python "$ADAPTER/scripts/build_runtime.py"` once, then add `--prebuilt-runtime` to generation commands. This reuses dependency layers, not target data or verifier outputs.
- **Codex:** regenerate `--split parity` tasks in a fresh directory. Only their agent images include Codex. For `--prebuilt-runtime`, first run `uv run --project "$ADAPTER" --frozen python "$ADAPTER/scripts/build_runtime.py" --codex`. The verifier and regular `default` and `easy` builds do not include the CLI.
- **Data terms:** the [dataset card](https://huggingface.co/datasets/VectorZhao/BlenderFaceBench) describes the source-specific licenses, including restrictions on FaceScape data. Do not publish generated tasks, verifier images or raw Oracle jobs. The adapter distributes the generator only.

## Installation / Prerequisites

Use Linux x86-64, Bash, Python 3.12, [uv](https://docs.astral.sh/uv/), Harbor 0.24.0, and Docker Compose v2 or Podman with a Compose v2 provider. Each task environment requests 8 CPUs and 16 GiB of memory. The Oracle requires neither a GPU nor a model API key.

Start in the adapters repository root. Keep the benchmark and adapter in **separate virtual environments**: both expose a Python package and CLI named `blenderfacebench`.

```bash
export ADAPTER="$PWD/src/blenderfacebench"
export BFB_ROOT="$(dirname "$PWD")/BlenderFaceBench-Open"
uv tool install 'harbor==0.24.0'
uv sync --project "$ADAPTER" --frozen

# For a new checkout only. Skip this block if v1.2 is already prepared.
(
  set -e
  gh repo clone BlenderFaceBench/BlenderFaceBench-Open "$BFB_ROOT"
  cd "$BFB_ROOT"
  git switch --detach 20d8db469da1b7aff4e9f3b5854f3c92da025d8a
  uv venv --python 3.12 .venv
  uv pip sync --python .venv/bin/python --require-hashes requirements.lock
  .venv/bin/python -m blenderfacebench fetch --dest data --revision v1.2 --with-private

  # Only needed for easy and parity
  gh repo clone USC-ICT/ICT-FaceKit third_party/ICT-FaceKit
  .venv/bin/python scripts/build_mean_face.py --facekit third_party/ICT-FaceKit --data data
)
```

The clone commands use [GitHub CLI](https://cli.github.com/). The adapter expects dataset commit `2cb931214415061ad61e97ff53bd359b3a6c7e2a`. `--with-private` downloads the grader inputs locally; it does not expose them to the agent.

## Troubleshooting

- **Wrong CLI or missing `fetch`:** run the fetch command inside the benchmark checkout with its own Python. Run the adapter from the adapters root with `uv run --project "$ADAPTER"`. Do not export the original checkout on `PYTHONPATH` in the adapter shell.
- **Digest mismatch:** verify the source revision and fetch v1.2 with `--with-private`. A missing mean-face script requires the ICT-FaceKit step, not a different dataset revision.
- **Missing or failing submission:** check `verifier/report.json` and `verifier/replay.log`. The script must build the entire head from a fresh scene without reading other files. A successful preview that depends on a local asset will not replay in the verifier.

## Citation

```bibtex
@misc{zhao2026blenderfacebenchevaluatingmultimodalcoding,
  title         = {BlenderFaceBench: Evaluating Multimodal Coding Agents on Interactive Fine-Grained 3D Head Reconstruction},
  author        = {Haochen Zhao and Yuanmeng Zhang and Dawei Zhu and Yifan Li and Zimo Meng and Zheng Li and Ruitao Liu and Bowen Qin and Yuhao Cheng and Haosheng Zou and Jeff Chen and Sujian Li},
  year          = {2026},
  eprint        = {2611.36353},
  archivePrefix = {arXiv},
  primaryClass  = {cs.AI},
  url           = {https://arxiv.org/abs/2611.36353}
}
```

## Authors & Contributions

**Benchmark:** Haochen Zhao and the BlenderFaceBench co-authors listed above developed the dataset, original Harbor tasks, agent harnesses and evaluation protocol.

**Harbor adapter:** [Haochen Zhao](https://github.com/HaochenZhao) packaged the task environments, added reproducible split selection and paired-run comparison, and validated the Oracle on both splits.
