# Project: Verified step-by-step geometry tutor

## Goal
A system where a small LLM explains olympiad geometry proofs step by step,
with each step verified by code and drawn on the figure. Research prototype
and a student pilot study; deadline-driven, so favor simple and working.

## Architecture
- dsl/: parser for construction language (`M = midpoint(B, C)`)
- verify/: numeric verifier (random instances, tolerance checks), step validator
- render/: SVG renderer from coordinates + draw ops
- data/: synthetic problem generator, train/val/test splits
- train/: QLoRA SFT scripts (TRL/Unsloth)
- web/: frontend + backend talking to a vLLM OpenAI-compatible server
- tests/: pytest

## Hard rules
- Python 3.12, uv, stdlib-only for now. No float `==`; use tolerances
  (default 1e-6).
- A claim is verified only if true on N=20 random non-degenerate instances.
- Reject degenerate instances (coincident points, parallel lines when a
  intersection is needed, near-zero denominators).
- Naming: points A,B,C; lines "AB"; angles "∠ABC" (vertex in the middle).
  Object IDs are stable; the UI depends on them. Do not rename.
- Every function has type hints and a pytest with one true and one false case.
- Do not change the step schema without asking me.

## Step schema (frozen)
{"id":"s3","kind":"given|derived|proposed","claim":"parallel(AB,CD)",
 "why":"alternate angles","uses":["s1","s2"],
 "draw":[{"op":"mark_parallel","objs":["AB","CD"]}]}
Draw ops: mark_parallel, mark_equal_len, mark_equal_angle, mark_right,
highlight, add_line, add_point.

## Predicates (v0)
collinear, concyclic, parallel, perp, eq_len, eq_angle, tangent

## Reference material (read, don't copy blindly)
- AlphaGeometry repo (google-deepmind/alphageometry): borrow predicate and
  construction definitions as a checklist and for translating IMO-AG-30.
  Check the license before copying code; attribute anything reused.

## Current task: constraint-based problem builder, step validator, problem set

Rules: do not change the step schema, tolerance defaults, or existing tests.
Only add tests. Stdlib only. Commit after each numbered item, with
`pytest -q` and `ruff check .` passing.

1. New constructions (each rejects degenerate input with the existing errors):
   - `rotate(P, center, degrees)` and `ray_point(A, B, degrees, length)`
   - `divide(A, B, m, n)`: point on AB with AP:PB = m:n
   - `incenter(A, B, C)`, `orthocenter`, `centroid`
2. New predicates: `length_is(A, B, value)` and `angle_is(A, B, C, degrees)`
   (tolerance-aware, usable as goals).
3. Parameter solver: a program may declare `param t in [lo, hi]` plus a
   `given:` constraint list (e.g. `collinear(A, F, D)`). Solve with bisection
   or secant (stdlib only), return all roots found, and raise a clear error
   if none or several are found.
4. `verify/steps.py`: validate a step list against the frozen schema (ids
   unique, `uses` refer to earlier steps, every claim verified, `given` steps
   match the problem's givens). Return per-step structured feedback:
   step id, failing instances, worst deviation.
5. `problems/` folder: encode these as JSON (program, givens, goal, steps, expected
   answer): (a) the whiteboard triangle with ∠ABE=∠CBE=40°, 2|EF|=|EB|,
   2|BD|=|DC|, answer α=50°; (b) right triangle AB=4, AC=3 with incenter D,
   answer |DB|=√10. Add a test that every file in `problems/` fully verifies.
6. `scripts/sabotage.py`: perturb true claims (swap points, change a vertex,
   swap predicate) and report the false-accept rate. Add it to the README.

### 1. Object-oriented structure
- `geometry/primitives.py`: frozen dataclasses `Point`, `Segment`, `Line`,
  `Circle`, `Angle` (vertex in the middle). Points keep stable string names
  (A, B, C...). Move distance, cross, dot helpers into these classes.
- `verify/predicates.py`: an abstract base class `Predicate` with
  `name`, `arity`, `check(*args, tolerance) -> bool`, and a
  `describe(*args) -> str` method. One subclass per predicate
  (Collinear, Concyclic, Parallel, Perpendicular, EqualLength, EqualAngle,
  Tangent). Add a `PREDICATES` registry dict keyed by name.
- Keep the existing function names (`collinear(a, b, c)`, ...) as thin
  wrappers around the classes so current tests and imports still work.
- `dsl/parser.py`: a `ConstructionParser` class with one method per
  operation (`_parse_point`, `_parse_midpoint`) so adding new operations
  means adding one method and one registry entry. Keep `parse_construction`
  as a wrapper. Keep AST-only parsing; never execute input.

### 2. Error handling
- Create `errors.py` with a hierarchy that subclasses ValueError so existing
  `pytest.raises(ValueError)` tests still pass:
  `GeometryError(ValueError)` -> `ParseError`, `DegenerateGeometryError`,
  `PredicateArgumentError`.
- `ParseError` carries: the source string, the failing construction, the
  reason, and a hint for the fix (e.g. "midpoint() takes exactly two
  point names, got 1").
- `DegenerateGeometryError` carries: predicate name, the argument values,
  the specific degeneracy (e.g. "points B and C coincide"), the measured
  value and the tolerance it failed against.
- Messages must be specific and actionable, not generic ("invalid
  construction syntax" is not acceptable).
- Never swallow exceptions; chain with `raise ... from error`.

### 3. Verbosity
- Use the stdlib `logging` module (logger per module). DEBUG: inputs, computed
  quantities, tolerance comparisons. INFO: predicate verdicts. WARNING:
  near-tolerance results (within 10x of the threshold). No bare `print`.
- Add an optional `verbose: bool` / `explain()` path that returns a short
  human-readable account of what a predicate computed and why it passed or
  failed. We will reuse this later for step explanations in the UI.

### 4. Tests (add, do not remove)
- For each error class: one test asserting the exception type and that the
  message includes the offending value.
- A test that near-tolerance results emit the warning.
- Parametrized tests for each degenerate case checking the specific message.

### 5. Housekeeping
- Add `.gitignore` (`__pycache__/`, `.venv/`, `.pytest_cache/`, `.ruff_cache/`)
  and `git rm --cached` the committed `.pyc` files.
- Add `pyproject.toml` with Python 3.12, pytest and ruff pinned.
- Update README and DECISIONS.md with the new structure and why.

Definition of done: tests pass, ruff clean, no new dependencies.

## Autonomous mode (Not Now)
Work through the backlog in order. After each item: run tests and ruff,
commit with a clear message, and append a dated entry to PROGRESS.md
(what changed, what was decided, what is uncertain).

Never: weaken or delete existing tests, loosen tolerances, edit the frozen
schema, add dependencies, or touch files outside this repo. If a test fails
and the fix would change a predicate's meaning, STOP and write the question
in PROGRESS.md instead of guessing. After 3 failed attempts at one item,
skip it and note why.

Backlog:
1. Task list above (items 1-6)
2. SVG renderer: draw points, lines, circles, and the draw ops (tick marks,
   angle arcs, parallel arrows, right-angle squares), stable object ids in
   the SVG for click-to-highlight
3. Add 20 more problems to problems/ across: triangle centers, inscribed
   angles, similar triangles, tangents (mark each as "needs review")
4. Synthetic generator: random constructions, discover true facts, emit
   verified step lists, with seeded, reproducible splits (no problem-family
   overlap between train/val/test)
5. README and DECISIONS.md updated for everything above

Stop condition: backlog finished, or 3 consecutive skipped items.