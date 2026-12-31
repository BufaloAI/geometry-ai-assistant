# Script workflows

Run these commands from the repository root after installing the development
tools with `uv sync --extra dev --extra web`.

## Generation and validation

- `generate_synthetic.py` creates v4 composed scenes, enforces canonical
  program-hash split separation and diversity thresholds, reports split/family
  metrics, and runs a hard-stop 500-goal sabotage gate.
- `prune_proofs.py` keeps only steps reachable from each generated goal,
  renumbers dependencies, revalidates proofs, and refreshes manifest hashes
  and proof-length statistics.
- `sabotage.py` measures false accepts from perturbations of verified claims.
- `evaluate_model.py` evaluates oracle proofs or an OpenAI-compatible model
  on both generated test splits and reports proof-quality metrics.
- `problem_spec.py` loads the JSON problem-spec format with clear validation
  errors.
- `score_parser.py` verifies whether predicted programs build figures and
  whether gold givens and goals hold on them.

```bash
uv run python -m scripts.generate_synthetic \
  --train-per-family 100 \
  --in-family-test-per-family 10 \
  --held-out-test-per-family 10 \
  --seed 2026
uv run python -m scripts.sabotage --n 20 --seed 7
uv run python -m scripts.prune_proofs --help
```

## Training and solving

- `export_sft.py` writes JSONL records containing prompts and frozen proof steps.
- `score_rollouts.py` applies the reward to rollout JSONL.
- `solve_loop.py` calls an OpenAI-compatible chat-completions server, verifies
  model steps, retries with structured failure feedback, and logs attempts.

```bash
uv run python -m scripts.export_sft data/synthetic \
  --split train --output data/sft.jsonl
uv run python -m scripts.score_rollouts data/sft.jsonl \
  --output data/rollout_scores.jsonl
uv run python -m scripts.evaluate_model data/synthetic --oracle
uv run python -m scripts.solve_loop \
  problems/centroid_midpoint_collinear.json --retry-cap 4 --n 20 --seed 7
```

For model evaluation or the solve loop, first start an OpenAI-compatible
server. Keep `-ngl 0` when GRPO is using the GPU:

```bash
cd /data/llama-install/llama.cpp/build-cuda/bin
./llama-server \
  -m /data/local-ai-models/Qwen3-4B-Q8_0.gguf \
  -ngl 0 -c 8192 --jinja \
  --chat-template-kwargs '{"enable_thinking": false}' \
  --host 127.0.0.1 --port 8080
```

Then run a model-backed command in another terminal:

```bash
OPENAI_BASE_URL=http://127.0.0.1:8080/v1 \
OPENAI_MODEL=Qwen3-4B-Q8_0 \
uv run python -m scripts.solve_loop \
  problems/centroid_midpoint_collinear.json --retry-cap 4 --n 20 --seed 7
```

Test these workflows and lint with:

```bash
uv run python -m pytest -q tests/test_solve_loop.py tests/test_evaluate_model.py \
  tests/test_reward_export.py tests/test_synthetic_generator.py
uv run ruff check .
```
