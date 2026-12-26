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

## Autonomous mode (run 2)
Work on this branch only. Complete the backlog in order. After each item:
run `pytest -q` and `ruff check .`, commit with a clear message, and append a
dated entry to PROGRESS.md (changes, decisions, anything UNCERTAIN).

Never: edit or delete existing tests, loosen tolerances, change the frozen
step schema, add dependencies, touch files outside the repo, or set any
problem's `review_status` to anything but "needs_human_review".
If a fix would change a predicate's or construction's meaning, STOP and write
the question in PROGRESS.md. After 3 failed attempts at one item, skip it and
say why. Stop after item 6 or after 3 consecutive skips.
Do not invent geometry that a problem statement doesn't give; record the gap.

Backlog:
1. Lint: fix remaining ruff errors with safe fixes only.
2. Problem "whiteboard_40deg_bisector": triangle ABC, E on AC, D on BC,
   F = AD ∩ BE. Givens: ∠ABE = ∠CBE = 40°, F is the midpoint of BE
   (2|EF| = |EB|), |DC| = 2|BD|, α = ∠C. Goal: angle_is(B, C, A, 50).
   Use the parameter solver on t = |AB|/|BC| with given collinear(A, F, D);
   expect AB = BC. Record in metadata that the original figure's right-angle
   mark at B conflicts with the text (80° vs 90°); the text wins.
   Steps: BE bisects B (given); Menelaus on triangle BEC gives E = midpoint
   of AC (derived); AB = BC (derived); ∠A = ∠C (derived); α = 50° (derived).
3. Property tests: every predicate and every problem in problems/ is
   invariant under translation, rotation, uniform scaling, and reflection of
   the figure (seeded, tolerance-aware).
4. SVG renderer (render/svg.py): points, segments, circles, labels, and the
   draw ops (mark_parallel, mark_equal_len, mark_equal_angle, mark_right,
   highlight, add_line, add_point). Stable ids (`pt-A`, `seg-AB`, `ang-ABC`),
   deterministic output, scale-normalized viewBox. Tests: valid XML, ids
   present, identical output for identical input.
5. Add 20 problems to problems/ from classic theorems (inscribed angles,
   triangle centers, similar triangles, tangents, Thales, Menelaus/Ceva
   basics). Write them in your own words, not copied from books. Every one
   must fully verify and have `review_status: needs_human_review`.
6. Rerun the sabotage script over all problems; record attempts, accepted
   count, and false-accept rate per category in PROGRESS.md and README.

## Run 3 backlog
Same rules as run 2, plus: if the false-accept rate is above 0 after
removing tautologies and truly-true mutants, STOP and report it.
1. Sabotage fix: detect tautological mutants (same angle by arm symmetry,
   identical sides) and drop them; report raw and adjusted rates. Add
   numeric mutants (angle_is ±1°, length_is ±1%) to test tolerance.
2. Randomize the 20 theorem problems: build each from free() points (or
   rotate/ray_point with random angles) so the givens hold by construction
   and shapes vary per instance. Avoid axis-aligned or symmetric figures.
3. Fix tangent_equal_segments: T is an external point, A and B are tangent
   points from T to the circle (use perp-to-radius constructions).
4. Add a test: for each problem not flagged `"shape": "unique"`, five seeds
   must give non-similar figures; unique-shape problems get a random
   similarity transform per instance.
5. Decide `parallel` for collinear lines (document it); add tests either way.
6. Rerun sabotage and record the adjusted rate.

## Run 4 backlog
1. Relabel `shape` honestly: only problems whose givens fix the shape up to
   similarity (the two whiteboard problems, the 3-4-5 incenter) may be
   `unique`. Inscribed-angle, square, Thales, orthocenter, and ray problems
   must be `general` and built from free points so the diversity test
   passes for real. Do not edit the test to make this pass.
2. Replace the verifier-based "truly true" exclusion with a file
   `sabotage_adjudication.json` of human-reviewed mutants (mutant, reason).
   Unlisted accepted mutants count as false accepts. Add structural
   tautology detection: an angle compared with itself or its arm-reversed
   form, and identical argument tuples.
3. Rerun sabotage. If any unadjudicated accept remains, STOP and list them.

## Run 4.1 Backlog
1. Fix tautology detection: an `eq_angle` or `eq_len` whose two sides are
   identical, or arm-reversed, after mutation. Add unit tests using exactly
   these cases: eq_angle(B,A,C,B,A,C), eq_angle(B,C,A,B,C,A),
   eq_angle(D,A,B,B,A,D).
2. Fill sabotage_adjudication.json with these entries (mutant, problem,
   reason), and keep it human-authored:
   - angle_is(B,A,C,50.0) in whiteboard_40deg_bisector: isosceles, A = C
   - parallel(A,E,E,C), parallel(E,F,B,F): collinear segments,
     direction-only parallel semantics (DECISIONS.md)
   - angle_is(A,B,E,90.0) in the three Thales-type problems: B on the
     circle with diameter AE (agent must check each program and say so)
3. Rerun sabotage. Expect 0 unadjudicated. If not, STOP and list them.

## Run 5: sabotage correctness
1. A mutant is a tautology only if the mutated claim is trivially true by
   structure (identical or arm-reversed angle sides, same segment reversed).
   Never classify by comparing argument tuples with the original claim.
   swap_predicate and numeric mutants must never be tautologies by that rule.
2. Add tests: swapping eq_len(A,B,C,D) to parallel(A,B,C,D) is counted as an
   attempt; angle_is(...,51) is an attempt.
3. Rerun. The attempt counts per category must be close to the raw counts
   (raw 235). Any accepted mutant not in sabotage_adjudication.json is a
   false accept: STOP and list them.
4. Do not edit existing tests except to fix tautology cases; list every
   test change in PROGRESS.md.

## Run 6: spec format and parser scoring
1. Define a JSON "problem spec" (objects, program, givens, goal) matching the
   problems/ files, plus a loader with clear errors.
2. scripts/score_parser.py: given gold specs and predicted specs, score
   each by (a) parses, (b) predicted program builds a figure, (c) the gold
   goal and given claims verify on the predicted figure. Do not score by
   string match. Report per-problem failures.
3. Add 5 fake "bad prediction" fixtures and tests for each failure mode.

## Run 7: synthetic generator
1. Random general constructions from free points, then discover true facts
   (collinear, concyclic, perp, equal angles and lengths) with the verifier,
   and emit step-schema proofs with draw ops.
2. Seeded splits by problem family (no family in two splits) and a
   manifest file with counts and hashes.
3. Run the sabotage check on 200 generated claims. STOP if any accepted.

## Run 8: reward and export
1. reward(program, steps) -> score from goal verified, fraction of steps
   verified, and draw-op validity. Penalize unsupported "derived" claims.
2. Export SFT JSONL (problem to steps) and a rollout-scoring script.
3. Tests that false steps score lower than true ones.

## Run 9: solve loop
OpenAI-compatible client (configurable URL), structured failure feedback
(step id, deviation, counterexample numbers), a retry cap of 4, clear
"unsolved" status, logging of every attempt.

## Run 10: multi-step, justified proofs (do not change the frozen schema)
1. Rule library (verify/rules.py): theorems as premise patterns to conclusions
   with a justification string, e.g. midpoint implies equal halves, equal
   radii in a circle, perpendicular implies right angle, angle chase
   (vertical, alternate, inscribed), Thales, angle-bisector facts. Each rule
   must be verified numerically on random instances before it is accepted.
2. Generator v2: forward-chain over verified facts using the rules to emit
   proofs of 2-8 steps, each step with `uses` links, a rule name in `why`,
   and draw ops. Include some `proposed` auxiliary constructions
   (add_point/add_line) that the proof then uses.
3. Reward: a one-step proof whose claim equals the goal and uses nothing
   scores low. Steps must use earlier steps or givens. Add tests with the
   centroid example above as a "trivial proof" fixture.
4. At least 30 families, split by family into train/validation/test; the 22
   hand-written problems are test-only and must NOT appear in sft.jsonl.
   Update the manifest with counts and per-file hashes, and dedupe.
5. Rerun sabotage on 200 generated claims. STOP on any unadjudicated accept.
6. Write the proof-length histogram and trivial-proof rate to PROGRESS.md.

## Run 11: data scale, honest labels, evaluation
1. Fix step kinds: `proposed` only for added auxiliary points/lines the proof
   uses; problem statement facts are `given`; construction facts get
   their own kind (STOP and ask me before changing the frozen schema; if I
   haven't answered, use kind "given" with a `source: "construction"` field
   instead). Add tests.
2. Generator v3: random point names and construction orderings, 30 existing
   families + at least 30 new ones (angle chase, inscribed angles, tangent,
   similar triangles, Ceva/Menelaus, cyclic quadrilaterals), 100+ instances
   per train family. Splits: train, in-family test (new instances), and
   held-out families. Handwritten problems stay test-only.
3. Prompt includes the relevant rule library entries (name + one-line
   statement), so held-out families are solvable in principle.
4. scripts/evaluate_model.py: OpenAI-compatible endpoint, runs both tests,
   reports goal accuracy, fraction of steps verified, trivial-proof rate,
   rule-name validity, draw validity; baseline mode; mock-server test.
5. Rerun sabotage on 500 generated claims; STOP on any unadjudicated accept.

## Run 12: diversity and leakage-proof splits
1. Canonical program hash (rename points by definition order, normalize
   whitespace) and use it everywhere. Add tests: zero canonical-hash overlap
   between train, in-family test, and held-out test, and zero between
   held-out families and train families.
2. Generator v4: compose constructions (random triangles, circles, midpoints,
   feet, reflections, extra distractor points), vary the goal among many
   discoverable facts, and cover 60+ families. Target: at least 1,500 distinct
   canonical programs in train, 200 in each test split.
3. In-family test = unseen canonical programs from seen families.
   Held-out test = unseen families.
4. Prompt rule library: the needed rule plus 5-7 distractor rules, shuffled.
5. Manifest diversity report: distinct programs per family, proof-length
   histogram, rule frequency, and thresholds enforced by tests.
6. `--baseline` renamed `--oracle` (gold-proof check). Add a real-model mode
   with a mock-server test.
7. Rerun sabotage on 500 claims; STOP on any unadjudicated accept.

## Run 13: web harness (develop against gold proofs; no model required)
Allowed new dependencies: fastapi, uvicorn (nothing else without asking).
1. Backend: load a problem file, evaluate its program with optional point
   position overrides for free points, re-verify every claim on the moved
   figure, return SVG (render/svg.py) plus per-claim status.
2. Frontend: one static HTML file, vanilla JS, no build step. Step list
   styled by kind (given / construction / derived / proposed) with a
   non-color cue as well. Click step: highlight its objects. Click object:
   show steps that use it. Drag free points: live update, claims show
   verified or broken.
3. POST /solve calls solve_loop against a configurable OpenAI-compatible
   URL, defaulting to a mock that serves the gold proof.
4. Logging: anonymous session id only, opt-in flag, log files in .gitignore,
   no names or free text stored.
5. Tests with a mock; localhost binding only by default; README with run steps.

## Runs 14-15: harness fixes, then chatbot page
Same autonomous rules as before. Allowed new dependencies: python-multipart,
httpx; dev-only: playwright (for headless UI tests). Never put API keys in
the repo; read them from environment variables. Do not change the frozen
proof-step schema or the verifier.

### Run 14: harness fixes
1. Add an optional `display` section to problem files: polygons, segments,
   circles, hidden points, optional label offsets. Backfill it for all
   problems in problems/ and for the generator output (triangles, circles,
   named segments). Fallback when absent: draw segments from given and goal
   claims. Hide construction helper points (e.g. R in the whiteboard problem).
2. Rendering polish: thin strokes (highlight only slightly thicker, a
   distinct color not red-fat), light polygon fill, labels offset away from
   incident lines, no label overlap, angle arcs and tick marks sized to the
   figure, viewBox fitted to the figure with margin.
3. Interaction: pointer-event dragging for free points (mouse and touch).
   For circles, a draggable center or point-on-circle handle. For `unique`
   problems, dragging translates and rotates the whole figure, and a
   parameter panel lists the numeric givens (angles, lengths, ratios);
   editing one re-solves with the parameter solver and re-verifies every
   claim, showing verified or broken per step. Dim objects not in the
   selected step.
4. Visual design pass: clean layout, consistent spacing and type scale,
   step cards with kind chips and a non-color cue, responsive down to a
   phone width, a clear "Goal" banner.
5. Playwright tests: each problem file loads, SVG has polygons where
   display requires them, a drag changes coordinates, claims re-verify, no
   console errors. Take screenshots into docs/screens/ for review.

### Run 15: chatbot page
1. Config file `config/app.toml`: product name (default "BufaloAI
   Turkish Mathematics Expert", editable), UI language (Turkish default,
   English toggle via i18n JSON files), provider URLs and model names.
2. Provider layer: OpenAI-compatible base URL and model, key from env; a
   mock provider for tests and development. Browser never sees the key.
3. Flow on /chat: (a) student types a problem or uploads an image;
   (b) the vision/text provider returns a problem spec; (c) show the parsed
   spec (objects, givens, goal, figure) as an editable form and require
   confirmation; (d) build the figure with the parameter solver; (e) run
   the solve loop; (f) show the proof in the harness view.
4. Follow-up chat ("why this step?") may only explain verified steps and
   cite their ids. Any new claim the model makes is either checked with
   verify_claim or shown labeled "unverified".
5. Honest failures: parse error asks the student to fix the form; unsolved
   shows the partial verified steps and says so.
6. Safety: render model output as text, never HTML; limit upload size and
   type by header sniffing; do not store uploads or chats unless the
   logging opt-in is on; localhost binding by default; rate limits.
7. Tests: mock provider end to end (text and image), XSS test, upload
   limits, confirmation required before solving.

## Run 15a: chat page (text only, mock provider)
Credits are limited: do items in order, commit after each, no refactors.
1. config/app.toml: product name (default "BufaloAI Turkish Mathematics
   Expert"), provider base URL and model, key from environment only.
2. Provider layer with an OpenAI-compatible client and a mock provider.
3. /chat: student types a problem, the provider returns a problem spec, show
   it as an editable form, require confirmation, then build the figure, run
   solve_loop, and show the result in the existing harness view.
4. Render model output as text only (no HTML). Unsolved: show verified
   partial steps and say so. No chat storage unless logging is opted in.
5. Tests: mock end to end, XSS, confirmation required before solving.

   ## Run 16: dependency-pruned proofs
1. Compute, for every generated proof, the steps reachable from the goal
   step via `uses`. Report the unreachable fraction per family and show 5
   examples of unreachable steps with their text.
2. Add `scripts/prune_proofs.py`: keep reachable steps only, renumber ids
   consistently (s1..sN), remap `uses`, drop draw ops of removed steps, and
   re-validate every proof with the step validator.
3. Fix the generator so new proofs don't add unreachable steps, or add
   explicit `uses` links where the premise is really used.
4. Re-export SFT, update the manifest with the new length histogram, and add
   a test: every training proof has zero unreachable steps.

Credits are limited: do items in order, commit after each one, keep changes
minimal, and do not refactor anything outside the listed items.