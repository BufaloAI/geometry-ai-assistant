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
- Python 3.12, uv, numpy. No float `==`; use tolerances (default 1e-6).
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

## Current task
Implement the construction DSL parser for point() and midpoint() declarations
and add audited numeric implementations of the v0 predicates with tests.

## Definition of done
Tests pass, ruff clean, no new dependencies without asking.