# Geometry problems

Each JSON file is a human-authored demo problem with its construction,
givens, goal, proof steps, and figure display metadata. Files are examples;
all retain their human-review status and are validated by tests.

From the repository root, validate every problem and its transformations with:

```bash
uv run python -m pytest -q tests/test_problem_files.py \
  tests/test_transform_invariance.py
uv run ruff check .
```
