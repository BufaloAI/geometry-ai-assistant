# Construction DSL

`parser.py` parses construction programs with Python's AST without executing
input. `evaluate.py` builds named geometry objects and provides seeded free
points.

From the repository root, run DSL and construction tests with:

```bash
uv run python -m pytest -q tests/test_dsl.py tests/test_task1_constructions.py \
  tests/test_task3_parameters.py
uv run ruff check .
```
