# BufaloAI Mathematics Demo

A local demo with two separate experiences: a geometry chat that requires
confirmation and checks proof steps against a numeric verifier, and a general
math page backed by an OpenAI-compatible llama.cpp server. General math
responses are always labelled **UNVERIFIED**. The geometry verifier does not
check general-math answers.

## Current implementation

- Immutable geometry primitives in `geometry/primitives.py`
- Scale-normalized numeric predicates with structured errors and explanations
- AST-only parser for multi-line construction programs
- Seeded random free-point placement and evaluation of common constructions
- pytest coverage for valid, invalid, degenerate, and near-tolerance cases
- A browser-based geometry harness with SVG figures, proof-step verification,
  drag/recheck interactions, and a confirmation-based geometry chat
- A configurable, bounded vision OCR step for image input; its transcription
  is editable and flows into the existing problem-spec parser
- A separate general-math page that renders model responses as text and
  explicitly marks them unverified

## Geometry pipeline and current limits

1. **Input and recognition:** student text is combined with an optional
   PNG/JPEG/WebP image. A separately configured vision endpoint extracts
   Turkish text, point labels, values, and diagram marks. The transcript is
   shown for correction and passed to the geometry spec parser. Images are
   limited to 5 MiB, signature-checked, and not saved.
2. **Confirmation and figure construction:** the parser returns objects,
   givens, goal, and a DSL construction program. The student must review and
   confirm it; the DSL evaluator then builds the coordinates.
3. **Proof and checking:** the geometry provider proposes proof steps. The
   solve loop checks the frozen schema and numerical claims, returns failure
   feedback, and retries. The final goal and steps are reported as verified
   only when the checks pass.
4. **Harness:** SVG rendering uses the DSL-built figure; dragging free points
   re-evaluates claims. Clicking blank canvas or elsewhere clears selection
   and restores the complete figure.
5. **Training assets:** synthetic generation, proof rewards, SFT export, and
   evaluation exist. Student submissions are not currently saved as rollouts
   or automatically added to a lemma library.

The main remaining geometry gap is a general figure builder that solves
arbitrary metric constraints. The current DSL evaluates explicit
constructions, while its parameter solver handles a constrained
single-parameter case. General construction synthesis and an image overlay
anchored to the student's original pixels are not implemented. A numeric
answer must be represented by the goal claim; there is no general
free-form-answer matcher. The default geometry provider is a fixed mock and
says so; real OCR-to-spec and proof generation require separately configured
model endpoints.

## Construction DSL

Each line assigns an operation result to a unique object name:

```text
A = free()
B = free()
P = free()
M = midpoint(A, B)
H = foot(P, A, B)
O = circumcenter(A, B, P)
omega = circumcircle(A, B, P)
R = reflection(P, A, B)
X = intersection(A, B, P, R)
T = angle_bisector_foot(A, P, B)
```

The free-point range is `[-1, 1]` on each axis by default. Supported
operations include `point(x, y)`, `free()` (`free_point()` is an alias),
`midpoint(A, B)`, `foot(P, A, B)`, `circumcenter(A, B, C)`,
`circumcircle(A, B, C)`, `intersection(A, B, C, D)`,
`reflection(P, A, B)`, and `angle_bisector_foot(A, B, C)`.
`circle_point(omega)` and `antipode(A, omega)` provide seeded circle samples
and opposite points.
Also supported are `rotate(P, O, degrees)`, `ray_point(A, B, degrees, length)`,
`divide(A, B, m, n)` (internal division with `AP:PB = m:n`), and the triangle
centers `incenter(A, B, C)`, `orthocenter(A, B, C)`, and
`centroid(A, B, C)`. Degenerate directions, ratios, or triangles are rejected
with structured geometry errors.
The parser uses Python's AST only; it never executes the input.
`evaluate_program(source, seed=...)` returns named `Point` and `Circle`
objects with repeatable random placement.

```python
from dsl.evaluate import evaluate_program

figure = evaluate_program("A = point(0, 0)\nB = free_point()", seed=7)
```

## Claim verification

Claims are parsed without execution and checked on independently seeded
instances. Degenerate instances are skipped; at least 15 usable instances
must pass for a result to be verified.

```python
from verify.claims import verify_claim

result = verify_claim(
    "A = free()\nB = free()\nM = midpoint(A, B)",
    "eq_len(A, M, M, B)",
    n=20,
    seed=7,
)
print(result.status, result.passed, result.failed, result.skipped_degenerate)
```

`result.status` is `verified`, `failed`, or `inconclusive`. The result also
contains the worst normalized predicate deviation.

## Proof-step validation

`validate_steps(program, steps, givens)` enforces the frozen step fields,
unique IDs, backward-only `uses` references, supported draw operations, and
given membership. Construction facts use `kind: "given"` with
`source: "construction"`; proposed steps must add an auxiliary point or line
and be used by a later proof step. Every parseable claim is checked over
random instances.

```python
from verify.steps import validate_steps

validation = validate_steps(program, steps, givens)
if not validation.valid:
    for step in validation.steps:
        if not step.valid:
            print(step.step_id, step.errors, step.failing_instances)
```

## Parameter constraints

One parameter can be varied over a closed numeric interval. Put construction
assignments after the declaration and equality constraints in a `given:`
block. The parameter may appear in point-coordinate arithmetic.

```text
param t in [-2, -0.5]
A = point(t, 0)
B = point(0, 0)
given:
length_is(A, B, 1)
```

`find_parameter_roots(source)` returns roots found in the interval.
`solve_parameter(source)` returns a unique root or raises `ParameterSolveError`
when no root or multiple roots satisfy the givens.

## Verified problem files

`problems/*.json` stores a construction program, givens, goal, frozen-schema
steps, and an expected answer. `tests/test_problem_files.py` validates every
problem's steps and goal on 20 seeded instances. The right-triangle incenter
and whiteboard 40-degree-bisector problems are included. The whiteboard
figure's right-angle mark is superseded by the 80-degree text in the stored
metadata.

## Sabotage check

Run deterministic point-swap, angle-vertex-change, and predicate-swap
perturbations against verified problem claims:

```bash
uv run python -m scripts.sabotage --n 20 --seed 7
```

The report shows accepted perturbations divided by attempts, overall and by
category. This is a sampled false-accept rate for the current problem set,
not a proof that untested claims or geometries are safe.

For the 22-problem set at `--n 20 --seed 7`, sabotage reports both raw and
adjusted rates. Tautologies and mutants that remain true under the stated
figure are excluded from the adjusted denominator:

| Mutation category | Raw accepted/attempts | Raw rate | Adjusted accepted/attempts | Adjusted rate |
|---|---:|---:|---:|---:|
| Point swaps | 3/88 | 3.41% | 0/85 | 0.00% |
| Angle-vertex changes | 6/48 | 12.50% | 0/42 | 0.00% |
| Predicate swaps | 2/75 | 2.67% | 0/0 | 0.00% |
| Numeric mutants | 0/24 | 0.00% | 0/6 | 0.00% |
| Overall | 11/235 | 4.68% | 0/133 | 0.00% |

No unadjudicated accepted mutants remain in the Run 4.1 rerun.

## Synthetic data and scoring

Generate 100 training examples per training family, plus in-family and
held-out-family test examples:

```bash
uv run python -m scripts.generate_synthetic \
  --train-per-family 100 \
  --in-family-test-per-family 10 \
  --held-out-test-per-family 10 \
  --seed 2026
```

The v4 generator covers 30 training families and 30 held-out families.
It composes varied construction scenes, derives goals from the certified rule
library, and uses name-independent canonical program hashes to prevent
cross-split leakage. The manifest reports per-split and per-family program
diversity, proof lengths, and goal-rule frequencies; default runs require at
least 1,500 distinct training programs and 200 distinct programs in each test
split. Prompts include the needed rule plus 5–7 seeded, shuffled distractors.
The generation command runs the hard-stop sabotage gate on 500 seeded goals;
any unadjudicated accepted mutant stops the run. Export training data and run
oracle evaluation on both test splits:

```bash
uv run python -m scripts.export_sft data/synthetic --split train --output data/sft.jsonl
uv run python -m scripts.score_rollouts data/sft.jsonl --output data/rollout_scores.jsonl
uv run python -m scripts.evaluate_model data/synthetic --oracle
```

For a model endpoint, pass `--base-url`, `--model`, and optionally `--api-key`
to `scripts.evaluate_model`. The report includes goal accuracy, verified-step
fraction, trivial-proof rate, rule-name validity, and draw validity for the
in-family and held-out-family tests. Only train-family examples are exported;
handwritten problems and either test split are excluded.

`verify.reward.reward(program, steps, givens=..., goal=...)` returns a scalar
reward from goal verification, step validity, draw validity, and penalties
for unsupported derived claims.

## Local web harness

From the repository root, install the project and browser dependencies:

```bash
uv sync --extra dev --extra web
uv run python -m playwright install chromium
```

Start llama.cpp in CPU-only mode, using the local Qwen3 GGUF. `-ngl 0` keeps
all model layers off the GPU; the server may be slow on CPU. Do not remove
this option while GRPO is using VRAM.

```bash
cd /data/llama-install/llama.cpp/build-cuda/bin
./llama-server \
  -m /data/local-ai-models/Qwen3-4B-Q8_0.gguf \
  -ngl 0 -c 8192 --jinja \
  --chat-template-kwargs '{"enable_thinking": false}' \
  --host 127.0.0.1 --port 8080
```

In another terminal, check the local server and start the site:

```bash
curl --fail http://127.0.0.1:8080/health
uv run --extra web python -m web_harness
```

Open `http://127.0.0.1:8000`. Both servers bind to localhost. Press `Ctrl+C`
in each terminal to stop them. The General math page uses the `general_math`
settings in `config/app.toml` (`GENERAL_MATH_BASE_URL` and
`GENERAL_MATH_MODEL` override the URL and model). The optional API key is read
from `GENERAL_MATH_API_KEY` (or `OPENAI_API_KEY`) in the server process only.
The browser never receives the key. The geometry chat stays on its mock
provider by default; configure `GEOMETRY_MODEL_BASE_URL`,
`GEOMETRY_MODEL_NAME`, and optionally `GEOMETRY_MODEL_API_KEY` to use an
OpenAI-compatible geometry provider instead.

The General math page is intentionally separate from verified geometry. Its
answers are not independently checked and the UI says so before and after a
response. The page defaults to the open Qwen3-4B-Q8_0 model and displays the
selected profile and model for each response. A separate GRPO profile appears
but is unavailable until `GENERAL_MATH_GRPO_BASE_URL` and
`GENERAL_MATH_GRPO_MODEL` point to a server for a completed checkpoint and
`GENERAL_MATH_GRPO_ENABLED=true` is explicitly set. Keep the open model
selected during training; do not serve or enable the GRPO checkpoint until
training is finished and it has been evaluated against the baseline.
For a deterministic geometry-chat demo with the default mock, ask:
“Show that a midpoint divides a segment into equal halves.” Review the parsed
objects, givens, construction, and goal; confirm the spec; then solve to show
the verified proof steps and figure.

For optional image OCR, use the separate vision model endpoint on port 8081.
Its local server command, including the multimodal projector's CPU-only flag,
is in [web_harness/README.md](web_harness/README.md). Do not start inference
while training if it would compete for system resources.
The OCR API is wired into the chat, but does not require SFT merely to be
usable as a pipeline stage. First evaluate the configured vision model on
held-out Turkish geometry images; the web-harness README lists the metrics and
recommends a structured, uncertainty-aware handoff to the spec parser.

The geometry harness loads problems from `problems/`, shows claim statuses,
lets you inspect steps and objects, and rechecks claims when free points move.
The anonymous-logging checkbox is off by default; opting in records only a
random session ID, timestamp, route template, and response status. Requests,
model answers, and problem text are not stored.

`POST /solve` uses a local mock that returns the selected problem's gold proof
by default. See [web_harness/README.md](web_harness/README.md) for the API
routes, local model-server setup, and demo-specific tests.

The chat page reads `config/app.toml` for the product name, provider base URL,
and model. `mock://` is the default provider and needs no credentials. For an
OpenAI-compatible provider, set `GEOMETRY_MODEL_BASE_URL` and
`GEOMETRY_MODEL_NAME`; set `GEOMETRY_MODEL_API_KEY` in the environment only.
Use the header selector to switch between English and Turkish; the choice is
stored in this browser. Turkish geometry explanations are requested from a
configured model provider in Turkish.
Enter a text problem or attach a supported image. The separate OCR endpoint
extracts text and diagram marks before the geometry parser runs. Its
transcript is shown for correction; reparse after editing it, then review the
construction, givens, and goal and confirm before solving. The verified
figure and proof appear in the existing harness. Text, OCR output, and images
are not saved; only the existing metadata-only logging opt-in applies.

Problems may include a `display` object with `polygons` (point-name lists),
`segments` (`name` and two `points`), circle object names, `hidden_points`,
and optional `label_offsets` as figure-relative `[x, y]` pairs. Without it,
the harness draws segments implied by givens and the goal. Unique figures
support pan/rotation and editable numeric givens; circle-point handles stay on
their circles when dragged.

Run the headless browser checks and save review screenshots with:

```bash
uv run python -m playwright install chromium
uv run python -m pytest -q tests/test_web_harness_browser.py
```

Screenshots are written to `docs/screens/`.

## Solve loop

Run a geometry problem against an OpenAI-compatible chat-completions server:

```bash
OPENAI_BASE_URL=http://127.0.0.1:8000/v1 \
OPENAI_MODEL=geometry-solver \
uv run python -m scripts.solve_loop problems/centroid_midpoint_collinear.json \
  --retry-cap 4 --n 20 --seed 7
```

The loop sends structured verifier feedback after invalid attempts, including
step IDs, worst deviations, failing-instance counts, and replayed
counterexample indices. It retries at most four times after the initial
attempt and logs every attempt to `data/solve_attempts.jsonl`. The final
status is `solved` or `unsolved`.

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
- `length_is(a, b, value)` for a target segment length
- `angle_is(a, b, c, degrees)` for a target angle in degrees
- `tangent(circle, line)`

Point-based predicates accept `(x, y)` tuples or named `Point` objects;
`tangent` accepts `Circle` and `Line` objects. The default tolerance is
`1e-6`, applied after normalizing the tested figure's bounding box to unit
scale. The `PREDICATES` registry exposes each predicate's `check()` and
`describe()` methods. Module loggers provide debug computations, info
verdicts, and warnings for near-tolerance comparisons.
`length_is` compares length relative to the tested segment's figure scale;
`angle_is` compares the angle in radians to the degree target converted to
radians.

## Requirements and setup

Python 3.12 or newer is supported. Production code has no third-party
dependencies. Install the pinned development tools with `uv`:

```bash
uv sync --extra dev
```

## Tests and lint

```bash
uv run python -m pytest -q
uv run ruff check .
```

To test the server-backed web behavior without starting llama.cpp, run the
mock-provider endpoint and browser tests:

```bash
uv run python -m pytest -q tests/test_app_settings.py tests/test_chat_provider.py tests/test_web_harness.py
uv run python -m pytest -q tests/test_web_harness_browser.py
```

The full tests and Ruff checks do not require model weights or GPU access.
Live llama.cpp inference was not run while GRPO was active; its CPU-only
startup command is documented above and still needs a manual smoke test.

## Repository layout

```text
geometry/  Immutable geometric primitives
dsl/       Safe construction parser and evaluator
verify/    Numeric predicates, claim verification, and step validation
problems/  JSON problem definitions verified by tests
render/    Deterministic SVG rendering
scripts/   Generation, evaluation, export, and solve commands
data/      Generated datasets and exports
config/    Local app and model endpoint settings
tests/     pytest coverage
web_harness/ Local FastAPI proof viewer and solver UI
CONTEXT.md Project rules and current task
DECISIONS.md Numerical and parser design rationale
```

Each functional section has a local README with its setup or test commands:
[config](config/README.md), [data](data/README.md), [dsl](dsl/README.md),
[geometry](geometry/README.md), [problems](problems/README.md),
[render](render/README.md), [scripts](scripts/README.md),
[tests](tests/README.md), [verify](verify/README.md), and
[web_harness](web_harness/README.md).

See [CONTEXT.md](CONTEXT.md) for the frozen proof-step schema and
[DECISIONS.md](DECISIONS.md) for tolerance and parser rationale.
