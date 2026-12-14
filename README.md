# Verified step-by-step geometry tutor

A research prototype for producing and checking olympiad geometry proofs.
The goal is to explain a proof one step at a time, verify geometric claims
numerically, and eventually draw each step on a figure.

## Current implementation

- Immutable geometry primitives in `geometry/primitives.py`
- Scale-normalized numeric predicates with structured errors and explanations
- AST-only parser for multi-line construction programs
- Seeded random free-point placement and evaluation of common constructions
- pytest coverage for valid, invalid, degenerate, and near-tolerance cases

Planned components include SVG rendering, random-instance step validation,
synthetic problem generation, model fine-tuning, and a web UI.

## Construction DSL

Each line assigns an operation result to a unique object name:

```text
A = point(0, 0)
B = point(4, 0)
P = free_point()
M = midpoint(A, B)
H = foot(P, A, B)
omega = circumcircle(A, B, P)
```

The supported operations are `point(x, y)`, `free_point()`,
`midpoint(A, B)`, `foot(P, A, B)`, and `circumcircle(A, B, C)`.
The parser uses Python's AST only; it never executes the input.
`evaluate_program(source, seed=...)` returns named `Point` and `Circle`
objects, with repeatable random placement when a seed is supplied.

```python
from dsl.evaluate import evaluate_program

figure = evaluate_program("A = point(0, 0)\nB = free_point()", seed=7)
```

## Geometry primitives and predicates

`geometry.primitives` provides frozen `Point`, `Segment`, `Line`, `Circle`,
and `Angle` dataclasses. Points retain stable names. Predicates are available
as classes and through the compatibility functions in
`verify/predicates.py`:

- `collinear(a, b, c)`
- `concyclic(*points)` for three or more points
- `parallel(a, b, c, d)`
- `perp(a, b, c, d)`
- `eq_len(a, b, c, d)`
- `eq_angle(a, b, c, d, e, f)`
- `tangent(circle, line)`

Point-based predicates accept `(x, y)` tuples or named `Point` objects;
`tangent` accepts `Circle` and `Line` objects. The default tolerance is
`1e-6`, applied after normalizing the tested figure's bounding box to unit
scale. The `PREDICATES` registry exposes each predicate's `check()` and
`describe()` methods. Module loggers provide debug computations, info
verdicts, and warnings for near-tolerance comparisons.

## Requirements and setup

Python 3.12 or newer is supported. Production code has no third-party
dependencies. Install the pinned development tools with `uv`:

```bash
uv sync --extra dev
```

## Tests and lint

```bash
uv run pytest -q
uv run ruff check .
```

## Repository layout

```text
geometry/  Immutable geometric primitives
dsl/       Safe construction parser and evaluator
verify/    Numeric predicates and future step validation
tests/     pytest coverage
CONTEXT.md Project rules and current task
DECISIONS.md Numerical and parser design rationale
```

See [CONTEXT.md](CONTEXT.md) for the frozen proof-step schema and
[DECISIONS.md](DECISIONS.md) for tolerance and parser rationale.
