# Verification modules

`claims.py` parses and verifies named geometry claims.
`steps.py` validates frozen proof-step schema, ordering, draw operations,
given membership, and claims across seeded random instances.
`reward.py` combines goal verification, step validity, draw validity, and
unsupported-derived-claim penalties into a scalar reward.
`solve.py` implements the retrying solve loop, replayed counterexamples,
the OpenAI-compatible HTTP client, JSONL attempt logging, and clear
`solved`/`unsolved` results.

From the repository root, run the verifier tests and lint with:

```bash
uv run python -m pytest -q tests/test_claims.py tests/test_task4_steps.py \
  tests/test_rules.py tests/test_solve_loop.py
uv run ruff check .
```

To exercise the model-backed solve loop, first start the CPU-only llama.cpp
server described in [web_harness/README.md](../web_harness/README.md), then
run:

```bash
OPENAI_BASE_URL=http://127.0.0.1:8080/v1 \
OPENAI_MODEL=Qwen3-4B-Q8_0 \
uv run python -m scripts.solve_loop \
  problems/centroid_midpoint_collinear.json --retry-cap 4 --n 20 --seed 7
```
