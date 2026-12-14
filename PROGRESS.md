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
