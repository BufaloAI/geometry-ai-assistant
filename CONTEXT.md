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

## Current task: claim verification over random instances

1. Define a program format with free points. Add a `free()` construction (or
   `point(random)`), sampled from a seeded RNG in a fixed range
   (document the figure scale in DECISIONS.md).
2. Add constructions: foot(P, A, B), circumcenter, circumcircle, line
   intersection, reflection, and angle bisector foot. Each rejects degenerate
   inputs with the existing error classes.
3. Add `verify/claims.py`: parse a claim string like `perp(A,D,B,C)` or
   `eq_angle(B,A,D,D,A,C)` into a predicate call over named points.
4. Add `verify_claim(program, claim, n=20, seed=...)` returning a result object:
   `verified` (true only if true on all non-degenerate instances), counts of
   passed, failed and skipped-degenerate instances, and the worst deviation.
   Require at least 15 usable instances, otherwise report "inconclusive",
   not "verified".
5. Tests: known theorems must verify (midpoint/perpendicular bisector facts,
   inscribed angles, Thales); deliberately false claims must fail, including
   near-misses; fixed seeds give reproducible results.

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