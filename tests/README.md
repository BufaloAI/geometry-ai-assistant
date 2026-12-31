# Test suite

The tests cover the geometry DSL, predicates and proofs, synthetic data,
OpenAI-compatible clients, and the local web site. The default test suite uses
mock model clients; it does not load model weights or use VRAM.

From the repository root, install project dependencies and run the complete
suite and lint:

```bash
uv sync --extra dev --extra web
uv run python -m pytest -q
uv run ruff check .
```

The browser tests also require Chromium:

```bash
uv run python -m playwright install chromium
uv run python -m pytest -q tests/test_web_harness_browser.py
```

OCR tests mock the vision endpoint and verify upload size/type checks and that
the transcription reaches the existing problem parser. No model inference is
used by the test suite.

The browser tests also cover English/Turkish switching, model/profile labels,
and the rule that a configured GRPO profile stays disabled until explicitly
enabled after training.

For local model-server setup and the one command that starts the demo site,
see [web_harness/README.md](../web_harness/README.md). Keep llama.cpp at
`-ngl 0` while GRPO is using VRAM.
