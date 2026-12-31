# Generated data

`synthetic/` contains reproducible generated geometry examples and its
manifest. `sft.jsonl` and `rollout_scores.jsonl` are derived exports. Do not
put textbook material, model weights, or API keys in this directory.

From the repository root, regenerate the synthetic splits, export training
records, and score them with:

```bash
uv run python -m scripts.generate_synthetic \
  --train-per-family 100 \
  --in-family-test-per-family 10 \
  --held-out-test-per-family 10 \
  --seed 2026
uv run python -m scripts.export_sft data/synthetic \
  --split train --output data/sft.jsonl
uv run python -m scripts.score_rollouts data/sft.jsonl \
  --output data/rollout_scores.jsonl
```

Test generation and exports without a model server:

```bash
uv run python -m pytest -q tests/test_synthetic_generator.py \
  tests/test_reward_export.py
uv run ruff check .
```
