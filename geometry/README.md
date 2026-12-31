# Geometry primitives

`primitives.py` defines the immutable points, segments, lines, circles, and
angles used by the DSL, verifier, and SVG renderer.

From the repository root, run primitive-related tests and lint with:

```bash
uv run python -m pytest -q tests/test_predicates.py \
  tests/test_task1_constructions.py tests/test_transform_invariance.py
uv run ruff check .
```
