# Progress

## 2026-12-14 — Task 1: New constructions

- Added `rotate`, `ray_point`, `divide`, `incenter`, `orthocenter`, and
  `centroid` to the safe construction parser and evaluator.
- Chose counterclockwise degrees for rotations, positive ray lengths, and
  internal division with positive ratio parts satisfying `AP:PB = m:n`.
  Triangle centers require a non-degenerate triangle.
- Added new tests without modifying existing tests. `uv run pytest -q`
  passed (99 tests); `uv run ruff check .` passed.
- No unresolved questions for this item.

## 2026-12-14 — Task 2: Goal predicates

- Added the `length_is` and `angle_is` predicates and registered wrappers,
  normalized residual reporting, and use as numeric-target claims.
- Length targets use the segment's normalized figure scale. Angle targets
  are expressed in degrees and compared in radians using the existing default
  angular tolerance. Invalid targets and degenerate points are rejected.
- Added new tests without modifying previous tests. `uv run pytest -q`
  passed (122 tests); `uv run ruff check .` passed.
- No unresolved questions for this item.

## 2026-12-14 — Task 3: Parameter solver

- Added a restricted parameter-program format, AST-safe arithmetic
  substitution in point coordinates, signed residuals for predicate roots,
  sampled interval scans with bisection, and explicit zero/multiple-root
  errors.
- Free points use the same seed at every candidate parameter, making the
  residual function deterministic. The all-roots API returns the root values;
  the convenience solver requires exactly one.
- Added tests for unique, multiple, absent, shared-constraint, angle, and
  invalid-expression cases without changing earlier tests.
- `uv run pytest -q` passed (135 tests); `uv run ruff check .` passed.
- No unresolved questions for this item.

## 2026-12-14 — Task 4: Step validation

- Added `verify/steps.py` to validate the frozen fields, unique IDs,
  backwards-only `uses` links, supported draw ops, given-claim membership,
  and every parseable claim through the random-instance verifier.
- Feedback includes per-step validity, failed/passed/skipped instance counts,
  worst deviation, and actionable error text.
- Added step-validation tests without modifying existing tests.
- Item validation pending.
