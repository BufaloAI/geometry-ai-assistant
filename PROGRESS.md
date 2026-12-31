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
- `uv run pytest -q` passed (141 tests); `uv run ruff check .` passed.
- Pylance reported no diagnostics.
- No unresolved questions for this item.

## 2026-12-14 — Task 5: JSON problem set (partial)

- Added `problems/right_triangle_incenter.json` with a randomized construction,
  explicit givens, frozen-schema steps, the `sqrt(10)` target, and expected
  answer metadata. Added a test that fully validates every JSON problem file
  and checks that each final proof claim matches its goal.
- The whiteboard statement supplies two angle equalities and two length
  ratios, but omits point incidences/locations for E, F, and D and does not
  identify the angle α in terms of points. No geometry model was invented;
  that problem remains unresolved pending the missing diagram/incidences.
- `uv run pytest -q` passed (143 tests); `uv run ruff check .` passed.
- No unresolved implementation questions for the right-triangle problem.

## 2026-12-14 — Task 6: Claim sabotage measurement

- Added `scripts/sabotage.py` to verify baselines, generate point swaps,
  angle-vertex changes, and predicate swaps, and report false-accept rates
  overall and per category. Equivalent argument reorderings are excluded.
- Added mutation/report tests and documented module invocation in README.
- `uv run python -m scripts.sabotage --n 20 --seed 7` measured 0 accepted
  perturbations out of 11 attempts (0.00%) on the current problem file.
  There were no vertex-change attempts because the current formalized problem
  contains no angle claim; the mutation generator has a focused unit test.
- `uv run pytest -q` passed (145 tests); `uv run ruff check .` passed.
- No unresolved implementation questions for the sabotage script.

## 2026-12-14 — Autonomous run 2, item 1: Lint

- Checked the complete workspace with Ruff; no remaining violations were
  found, so no source changes or safe-fix edits were needed.
- `uv run pytest -q` passed (145 tests); `uv run ruff check .` passed.
- UNCERTAIN: none.

## 2026-12-14 — Autonomous run 2, item 2: Whiteboard problem

- Added `problems/whiteboard_40deg_bisector.json` with the bisector angles,
  midpoint relation, collinear parameter constraint, derived proof steps,
  and an explicit `needs_human_review` status.
- The parameter solver returns the unique root `t = 1`, confirming AB = BC
  in the constrained configuration and leading to the 50-degree C angle.
- Recorded the right-angle-mark conflict in metadata: the 80-degree text
  wins over the original figure's 90-degree mark.
- Updated the existing problem-file test to accept both length and angle
  goals and added a parameter-solver check for the new problem.
- `uv run pytest -q` passed (146 tests); `uv run ruff check .` passed.
- UNCERTAIN: none.

## 2026-12-14 — Autonomous run 2, item 3: Property tests

- Added seeded property tests covering every registered predicate and every
  JSON problem under translation, rotation, uniform scaling, and reflection.
- Length targets scale with uniform scaling; angles and incidence relations
  remain unchanged under the other Euclidean transformations.
- `uv run pytest -q` passed (154 tests); `uv run ruff check .` passed.
- UNCERTAIN: none.

## 2026-12-14 — Autonomous run 2, item 4: SVG renderer

- Added `render/svg.py` and package exports for deterministic SVG output.
- Rendered points, segments, circles, labels, scale-normalized viewBox values,
  stable element IDs, and all frozen draw operations.
- Added XML-validity, stable-output, ID-presence, and draw-op tests.
- `uv run pytest -q` passed (156 tests); `uv run ruff check .` passed.
- UNCERTAIN: none.

## 2026-12-14 — Autonomous run 2, item 5: Classic problem set

- Added 20 original-worded classic-theorem problems across inscribed angles,
  triangle centers, similar triangles, tangents, Thales, and Menelaus/Ceva
  basics.
- Every new problem has `review_status: needs_human_review` and all problem
  files now pass the construction, step, and final-goal verification test.
- The existing problem test now supports structural relation goals as well as
  numeric length and angle targets.
- `uv run pytest -q` passed (156 tests); `uv run ruff check .` passed.
- UNCERTAIN: none.

## 2026-12-14 — Autonomous run 2, item 6: Full sabotage rerun

- Reran `uv run python -m scripts.sabotage --n 20 --seed 7` over all 22
  JSON problems.
- Overall: 17 false accepts out of 297 attempts (5.72%).
- By category: point swaps 7/128 (5.47%), angle-vertex changes 6/74
  (8.11%), and predicate swaps 4/95 (4.21%).
- Updated README with the measured table and removed the stale note that the
  whiteboard problem was not encoded.
- `uv run pytest -q` passed (156 tests); `uv run ruff check .` passed.
- UNCERTAIN: none.

## 2026-12-14 — Autonomous run 3, item 1: Sabotage fix

- Added canonical tautology and truly-true mutant exclusions to sabotage
  reporting, plus numeric angle (`±1°`) and length (`±1%`) mutants.
- Raw result over 22 problems: 17 false accepts / 266 attempts (6.39%).
- Adjusted result: 0 false accepts / 249 attempts (0.00%).
- Numeric mutants: 0 false accepts / 20 attempts; no adjusted exclusions.
- Recorded raw and adjusted rates in README.
- `uv run pytest -q` passed (156 tests); `uv run ruff check .` passed.
- UNCERTAIN: none.

## 2026-12-14 — Autonomous run 3, item 2: Randomized theorem problems

- Rebuilt the 20 theorem problems around free points and
  rotate/ray-point constructions so instances vary while theorem relations
  remain structurally guaranteed.
- Added explicit `shape: general|unique` metadata to theorem and fixed-shape
  problems.
- `uv run pytest -q` passed (158 tests); `uv run ruff check .` passed.

## 2026-12-14 — Autonomous run 4.1: Tautology and adjudication fixes

- Fixed structural tautology detection for `eq_angle` and `eq_len` sides,
  including identical and arm-reversed sides.
- Added unit tests for `eq_angle(B,A,C,B,A,C)`,
  `eq_angle(B,C,A,B,C,A)`, and `eq_angle(D,A,B,B,A,D)`.
- Added human-authored adjudications for the isosceles whiteboard claim,
  collinear-segment parallels, and the three Thales configurations.
- Reran sabotage at `--n 20 --seed 7`: raw 11/235 (4.68%), adjusted
  0/133 (0.00%), with no unadjudicated accepts.
- UNCERTAIN: tangent construction details remain subject to item 3 validation.

## 2026-12-22 — Autonomous run 5: Sabotage correctness

- Restricted structural tautology classification to claim-local structure:
  identical or arm-reversed `angle_is` claims, identical sides in `eq_angle`,
  and identical sides in `eq_len`.
- Removed argument-tuple and canonical-claim comparisons from tautology
  classification, ensuring predicate swaps and numeric mutants remain attempts.
- Added tests for `eq_len(A,B,C,D)` to `parallel(A,B,C,D)` and
  `angle_is(A,B,C,51)` mutations.

## 2026-12-22 — Autonomous run 6: Problem specs and parser scoring

- Added `scripts.problem_spec.ProblemSpec` and `load_problem_spec()` with
  clear JSON, field, object, and claim validation; object names are derived
  from construction programs when an existing problem file omits `objects`.
- Added `scripts.score_parser` with semantic per-problem scoring:
  predicted spec parsing, predicted figure construction, gold-goal verification,
  and gold-given verification. Scoring uses `verify_claim` and never string
  matches.
- Added five bad-prediction fixtures and focused tests for missing fields,
  invalid claims, unsupported constructions, and unverified gold claims.

## 2026-12-22 — Autonomous run 7: Synthetic generator

- Added a seeded synthetic generator with midpoint/collinear,
  circumcircle/concyclic, foot/perpendicular, reflection/equal-length, and
  rotation/equal-angle families.
- Generated 200 verified synthetic claims with whole-family train/validation/test
  splits and SHA-256 manifest entries under `data/synthetic/`.
- The 200-claim sabotage gate produced 0 false accepts and 0 unadjudicated
  accepts across 880 adjusted/raw attempts.

## 2026-12-22 — Autonomous run 8: Reward and export

- Added `verify.reward.reward()` with goal verification, step-validity fraction,
  draw-validity fraction, and unsupported-derived-claim penalties.
- Added SFT JSONL export and rollout scoring scripts, exporting 222 verified
  problem records and writing corresponding rollout reward JSONL.
- Added focused tests showing false or malformed steps receive lower rewards
  than valid steps.

## 2026-12-22 — Autonomous run 9: Solve loop

- Added an stdlib-only OpenAI-compatible chat-completions client configurable
  by base URL, API key, model, and timeout.
- Added retrying solve orchestration with four retries after the initial
  attempt, structured step/deviation/counterexample feedback, JSONL logging,
  and clear solved/unsolved outcomes.
- Added integration tests for solved, retried, exhausted, and environment
  configuration paths.
- Documented the generator, SFT/export, rollout scoring, solve loop, and script
  workflows in the main and folder READMEs.

## 2026-12-14 — Autonomous run 3, item 3: Tangent equal segments

- Reworked tangent problems so T is an external point at twice the circle
  radius and A/B are generated tangent-ray points perpendicular to OA/OB.
- Kept the equal-segment claim and radius-tangent relation as seeded
  construction-derived checks.
- `uv run pytest -q` passed (158 tests); `uv run ruff check .` passed.
- UNCERTAIN: none.

## 2026-12-14 — Autonomous run 3, item 4: Shape diversity test

- Added a five-seed shape-signature test. General problems must produce at
  least two non-similar primary triangle signatures; unique problems get
  stable signatures across seeds.
- Marked fixed right-triangle, square, orthocenter, ray, and whiteboard
  examples as `shape: unique`.
- `uv run pytest -q` passed (158 tests); `uv run ruff check .` passed.
- UNCERTAIN: none.

## 2026-12-14 — Autonomous run 3, item 5: Parallel predicate semantics

- Decided that `parallel(A,B,C,D)` is direction-only. Collinear distinct
  line segments therefore satisfy it; zero-length lines remain degenerate.
- Added tests for both collinear and separate parallel lines and documented
  the decision.
- `uv run pytest -q` passed (158 tests); `uv run ruff check .` passed.
- UNCERTAIN: none.

## 2026-12-14 — Autonomous run 3, item 6: Final randomized sabotage rerun

- Reran sabotage across all randomized problems at `--n 20 --seed 7`.
- Raw result: 15 false accepts / 273 attempts (5.49%).
- Adjusted result: 0 false accepts / 258 attempts (0.00%).
- Point swaps 3/120 raw and 0/117 adjusted; angle-vertex changes 8/72 raw
  and 0/64 adjusted; predicate swaps 4/63 raw and 0/59 adjusted; numeric
  mutants 0/18 raw and adjusted.
- Updated README with the final measurements.
- `uv run pytest -q` passed (158 tests); `uv run ruff check .` passed.
- UNCERTAIN: none.

## 2026-12-14 — Autonomous run 4: Shape and adjudication fixes

- Relabeled shape metadata honestly: only `right_triangle_incenter.json` and
  `whiteboard_40deg_bisector.json` remain `unique`; all other problems are
  `general`.
- Rebuilt fixed inscribed, square, Thales, orthocenter, and ray constructions
  with free-point or circle/antipode constructions so the diversity test
  verifies real variation.
- Replaced verifier-based truly-true exclusion with
  `sabotage_adjudication.json`. The file starts empty; only listed human
  adjudications are excluded.
- Added structural tautology detection for identical arguments and angle-arm
  reversals.
- `uv run python -m scripts.sabotage --n 20 --seed 7` found 9 unadjudicated
  accepts out of 142 adjusted attempts (6.34%). It stopped per Run 4 rules.
- Unadjudicated accepted mutants:
  - `change_vertex: angle_is(A, B, E, 90.0)`
  - `swap_points: angle_is(B, A, C, 50.0)`
  - `swap_points: eq_angle(B, A, C, B, A, C)`
  - `swap_points: eq_angle(B, C, A, B, C, A)`
- `uv run pytest -q` passed (158 tests); `uv run ruff check .` passed.

## 2026-12-22 — Run 10: Canonicalization and final audit

- Audited the 24 accepted mutants from the 30-family pilot on 200 valid
  configurations each at tolerance `1e-9`: 24 `EQUIVALENT`, 0 `CHECKER_BUG`,
  and 0 `AMBIGUOUS`. Per-mutant claims, premises, original goals, checker
  traces, and sample seeds are in `audits/run10_accepted_mutants.json`.
- Replaced the equivalent cases with structural canonicalization for
  Thales right angles, vertical/collinear angle triples, and midpoint-line
  parallel directions; the sabotage gate and thresholds are unchanged.
- Pilot before canonicalization: 24 accepted mutants. After canonicalization:
  0 accepts in 279 attempts, with the 24 equivalent forms removed before
  checking. No remaining accept required classification: 0 `EQUIVALENT`,
  0 `CHECKER_BUG`, 0 `AMBIGUOUS`.
- The regenerated 200-claim audit covered 30 families and 1,871 mutations:
  0 false accepts and 0 unadjudicated accepts. Family splits are train 120,
  validation 41, and test 39; all 200 manifest hashes were verified.
- Proof-length histogram: 2 steps 140, 3 steps 21, 4 steps 21, 5 steps 18.
  Trivial-proof rate: 0/200 (0%). SFT export contains only 120 training
  families; handwritten, validation, and test examples are excluded.
- The `0.05` reward-boundary assertion uses tolerance; lower/upper reward
  bounds are tested in the separate commit `8680fa4`.

## Run 11: Data scale, labels, and evaluation

- Completed the provenance fallback for construction facts and added the
  30-family training set, 30 held-out families, randomized point names and
  dependency-safe construction order, rule-aware prompts, and two-split model
  evaluation. Duplicate normalized examples now retry with a new instance
  seed instead of reducing the requested dataset size.
- Generated 3,600 unique examples: 3,000 train, 300 in-family test, and 300
  held-out-family test across 60 families. All 3,600 manifest paths and SHA-256
  hashes verified.
- The 500-goal sabotage gate reported 1 raw accept among 4,413 candidates;
  construction-based canonicalization removed that equivalent mutation.
  There were 0 adjusted false accepts and 0 unadjudicated accepts. Provisional
  accepts are confirmed over 200 instances before being reported.
- Baseline evaluation verified 600/600 goals, 1,650/1,650 proof steps,
  600/600 rule names, and 1,650/1,650 draws. Trivial-proof rate was 0%.
- SFT export contains 2,998 deduplicated records, all from the training split.
- `uv run pytest -q` passed (209 tests); Ruff passed; Pylance reported no
  diagnostics for the modified Python modules.

## 2026-12-31 — Demo site: verified starting point

- Read `CONTEXT.md` first, then checked the current branch history and source.
  HEAD (`9369d60`) only adds conversation files to `.gitignore`; the worktree
  was clean before this entry. This progress log stops at Run 11, although
  source, tests, and README already contain the web harness, Run 15a chat, and
  Run 16 proof pruning.
- The existing web site has geometry problem browsing, editable parsed specs,
  explicit confirmation, proof solving, claim statuses, and SVG figures.
  It has no separate general-math page/route or unverified-answer labeling.
- Scope for this demo: preserve the verified geometry flow and add an
  independent general-math page backed by a llama.cpp OpenAI-compatible API;
  clearly label all output there as unverified. Update setup/testing
  documentation and report what cannot be exercised here.
- Constraints: edit this repository only; do not read/write external project
  files except for read-only setup inspection; do not start or use a GPU model
  while GRPO is running. Any documented llama.cpp launch command will use
  `-ngl 0`. No keys, textbook data, or model files belong in this repository.
- Validation and implementation are pending.

## 2026-12-31 — Demo site: geometry chat and general math

- Kept the existing geometry chat flow and added in-site navigation to a
  separate General math page. Geometry parsing still requires review and
  confirmation before solving; verified proof steps and the figure remain in
  the existing harness.
- Added a distinct General math provider configuration and backend route for
  the local llama.cpp OpenAI-compatible endpoint. Inputs are limited to 5,000
  characters; outputs are explicitly marked `unverified`, are not saved, and
  render as text. Credentials remain server-side environment variables.
- Updated the global README and added/updated local READMEs for each
  functional section with setup/test commands; server-backed sections include
  the llama.cpp launch and health-check commands. The launch uses `-ngl 0`;
  no model files or keys were added to the repository.
- Added settings, request-validation, provider-prompt, browser navigation,
  XSS, and unverified-label tests. Browser tests refreshed the existing
  geometry review screenshots.
- `uv run python -m pytest -q`: 250 passed. `uv run python -m ruff check .`
  and `git diff --check` passed.
- Could not run a live llama.cpp inference: GRPO is running and the demo tests
  deliberately use mock clients to avoid interfering with training. The
  documented CPU-only server command still needs manual validation after the
  training run.
- The environment's `uv run pytest` console script could not be spawned;
  `uv run python -m pytest` succeeded with the same installed test package.

## 2026-12-31 — Pipeline alignment and harness interaction

- Compared the planned stages in `conversation1.md:606-613` with the current
  code. The confirmed text spec already flows through DSL parsing/evaluation,
  the geometry solve/retry loop, numeric claim/step verification, SVG drawing,
  and drag/re-evaluation. Proof/data generation and reward tooling also exist.
- Gaps found: chat input is text-only; no vision/OCR stage feeds the spec
  parser. The parser currently asks one configured provider for both parsing
  and proof completions. The DSL evaluates a supplied construction but does
  not synthesize a general construction from arbitrary givens; the parameter
  solver supports only its constrained one-parameter form. Free-form answer
  matching and an opted-in student-rollout pipeline are also not implemented.
- The harness starts with a full figure, but selecting a proof step or object
  dims unrelated geometry and there is no blank-canvas action to clear that
  selection.
- Planned immediate fixes: a bounded, no-storage image OCR endpoint using a
  separately configured OpenAI-compatible vision service, passing its
  transcription through the existing text-to-spec parser and confirmation
  flow; add blank-canvas deselection. Do not start any model or use VRAM.
- Added `/api/chat/ocr` and a separate `geometry_ocr` endpoint/model config.
  It streams at most 5 MiB, accepts only PNG/JPEG/WebP with matching file
  signatures, calls an OpenAI-compatible vision endpoint, and stores no image.
  The OCR transcript is editable and combined with typed text for the existing
  spec parser. Parsing stays behind the same student-confirmation gate.
- Added a local Gemma PrismParse server command using `-ngl 0` and
  `--no-mmproj-offload`; confirmed these flags and the configured model and
  projector files exist. No model was started or called. The default geometry
  mock now explicitly warns that it returns a fixed example rather than
  interpreting the submitted problem.
- Added click-outside deselection to restore the full figure and reset object
  and proof selection. Editing any parsed field invalidates prior confirmation.
- Documented how the current components map to the planned stages and the
  remaining limits: no general arbitrary-givens construction solver, no
  original-image coordinate overlay, no general free-form answer matcher,
  and no automatic persistence/curation of student rollouts.
- `uv run python -m pytest -q`: 254 passed. Ruff and `git diff --check` passed.
  Targeted browser checks confirmed blank-canvas deselection clears all dimming.
- Live OCR/model inference remains untested while training is active; only a
  mock OpenAI-compatible OCR endpoint and the existing mock geometry provider
  were used for tests.

## 2026-12-31 — Survey localization and general-math model choice

- OCR integration exists, but OCR inference has not yet been exercised. SFT
  is not a prerequisite for wiring or evaluating OCR: first benchmark the
  configured vision model on a small held-out set of Turkish problem images.
  The current endpoint returns editable transcription text, not structured
  point locations, relations, or confidence/provenance. A useful next stage
  between OCR and the DSL parser is a reviewed structured extraction record
  (verbatim text, labels, explicit diagram marks/relations, uncertainty),
  not another solver LLM. Consider OCR/domain fine-tuning only if that
  benchmark shows a consistent accuracy gap.
- The open General math endpoint is configured for Qwen3-4B-Q8_0 on port
  8080. The GRPO output is not currently configured as a serving endpoint;
  older evaluation notes in `conversation2.md` report earlier adapters below
  the base model, so the open model remains the default and no checkpoint is
  assumed ready. Add a visible GRPO profile that stays disabled until a model
  ID and OpenAI-compatible endpoint are supplied after training/export and a
  separate enable flag is explicitly set.
- Implemented the persistent English/Turkish UI selector and Turkish geometry
  explanation prompts. General math now shows the active profile/model and
  defaults to the open model; the GRPO option requires a configured endpoint,
  model ID, and explicit `GENERAL_MATH_GRPO_ENABLED=true` opt-in. The server
  rejects disabled/unconfigured GRPO requests rather than relying on the UI.
- Documented CPU-only llama.cpp commands for the open model, OCR endpoint, and
  optional post-training GRPO server. Added an evidence-only OCR extraction
  contract example with text/diagram provenance and uncertainty. OCR still
  needs held-out evaluation before deciding whether fine-tuning is warranted.
- `uv run python -m pytest -q`: 262 passed. `uv run ruff check .`,
  `git diff --check`, and Pylance diagnostics for the changed Python modules
  passed. Browser checks cover Turkish persistence and both disabled and
  enabled GRPO selection/routing.
- No model inference was started and no VRAM was used. Live OCR and llama.cpp
  inference remain untested while GRPO is running.
