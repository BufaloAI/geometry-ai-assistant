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
- Added new tests without modifying previous tests. Item validation still
  pending.
- No unresolved questions for this item.
