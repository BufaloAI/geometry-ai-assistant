# Verified step-by-step geometry tutor

A research prototype for producing and checking olympiad geometry proofs.
The goal is to explain a proof one step at a time, verify geometric claims
numerically, and eventually draw each step on a figure.

## Project status

Current implementation:

- Safe construction DSL parsing for `point()` and `midpoint()`
- Numeric implementations of the v0 predicates
- Degenerate-geometry rejection
- Unit tests for valid, invalid, true, false, and degenerate cases
- A design decision log in `DECISIONS.md`

Planned components include SVG rendering, random construction-instance verification,
step validation, synthetic problem generation, model fine-tuning, and a web UI.

## Construction DSL

The parser accepts one construction assignment at a time:

```text
A = point(1, -2.5)
M = midpoint(B, C)
```

`point()` requires two finite numeric literals. `midpoint()` requires two distinct
point names. Input is parsed through Python's AST and is never executed.

Example:

```python
from dsl.parser import parse_construction

construction = parse_construction("M = midpoint(B, C)")
print(construction)
```

## Predicates

The v0 numeric predicates are in `verify/predicates.py`:

- `collinear(a, b, c)`
- `concyclic(a, b, c, d)`
- `parallel(a, b, c, d)`
- `perp(a, b, c, d)`
- `eq_len(a, b, c, d)`
- `eq_angle(a, b, c, d, e, f)`
- `tangent(center, radius, a, b)`

Points use `(x, y)` tuples. The default tolerance is `1e-6`. Predicate comments
describe the underlying vector, area, circle, distance, or angle calculation.
No exact float comparisons are used.

## Requirements

- Python 3.12
- `uv` for environment and package management
- `numpy` for planned numerical verification

The current code only requires the Python standard library. No dependencies
should be added without review.

## Setup

From the repository root:

```bash
uv python install 3.12
uv venv --python 3.12
source .venv/bin/activate
uv pip install pytest ruff
```

## Tests

```bash
pytest -q
ruff check .
```

The test suite includes one true case and one false case for each predicate,
plus DSL parsing and degenerate-input coverage.

## Repository layout

```text
dsl/       Construction language parser
verify/    Numeric predicates and future verification logic
tests/     pytest coverage
CONTEXT.md Project rules and current task
DECISIONS.md Numerical and parser design rationale
README.md  Project overview and setup
```

## Design rules

- Use a `1e-6` tolerance for floating-point comparisons.
- Reject coincident points and other non-degenerate-definition failures.
- Keep point names stable; use `A`, `B`, `C`, and similar object IDs.
- Keep step IDs and the frozen proof-step schema unchanged unless requested.
- Add type hints to functions and true/false tests for new behavior.

See [CONTEXT.md](CONTEXT.md) for the project contract and
[DECISIONS.md](DECISIONS.md) for the methods rationale.
