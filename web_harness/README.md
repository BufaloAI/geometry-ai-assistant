# Local demo site

The site serves two distinct flows:

- **Geometry chat:** parse a problem, review and edit the proposed spec,
  explicitly confirm it, then solve. The geometry pipeline verifies steps
  and renders a figure. It accepts text and optional image input. The mock is
  the default for spec parsing and proof generation.
- **General math:** ask the configured OpenAI-compatible model a math
  question. Answers are not independently checked and are always labelled
  **UNVERIFIED**. They are returned as text, not HTML.

## Install and start

From the repository root, install the web and test dependencies:

```bash
uv sync --extra dev --extra web
uv run python -m playwright install chromium
```

For General math, start the local Qwen3 server using CPU only. The explicit
`-ngl 0` prevents GPU layer offload; keep it in place while GRPO is running.
Run the binary from its build directory so its shared libraries are found.

```bash
cd /data/llama-install/llama.cpp/build-cuda/bin
./llama-server \
  -m /data/local-ai-models/Qwen3-4B-Q8_0.gguf \
  -ngl 0 -c 8192 --jinja \
  --chat-template-kwargs '{"enable_thinking": false}' \
  --host 127.0.0.1 --port 8080
```

Check server readiness and start the app in another terminal:

```bash
curl --fail http://127.0.0.1:8080/health
uv run --extra web python -m web_harness
```

Open `http://127.0.0.1:8000`. Both processes are localhost-only; stop each
with `Ctrl+C`. Use the language selector for English or Turkish; the choice
persists in this browser. Geometry proof explanations follow the selected
language when using a model provider.

For image input, the site sends the image to a separate, OpenAI-compatible
vision OCR endpoint. Once training is finished and resources are available,
start the local Gemma PrismParse server in another terminal (also CPU-only;
`--no-mmproj-offload` prevents the projector from using VRAM):

```bash
cd /data/llama-install/llama.cpp/build-cuda/bin
./llama-server \
  -m /data/local-ai-models/Gemma-4-E4B-PrismParse-Clean-Q8_0.gguf \
  --mmproj /data/local-ai-models/mmproj-Gemma-4-E4B-PrismParse-Clean-F16.gguf \
  -ngl 0 --no-mmproj-offload -c 8192 \
  --host 127.0.0.1 --port 8081
```

Check it with `curl --fail http://127.0.0.1:8081/health`. Image parsing uses
this OCR output as source material for the existing text-to-spec parser.
Review and correct the transcription and parsed spec before confirming.
Uploads are limited to 5 MiB, checked against PNG/JPEG/WebP file signatures,
and never stored. If anonymous logging is explicitly enabled, only the route,
time, status, and random session ID are logged, never the image or transcript.

`config/app.toml` configures the providers independently. The General math
page defaults to `http://127.0.0.1:8080/v1` and model `Qwen3-4B-Q8_0`.
Override these with `GENERAL_MATH_BASE_URL` and `GENERAL_MATH_MODEL`.
Credentials, if needed for a remote OpenAI-compatible service, must be set
in the server environment as `GENERAL_MATH_API_KEY` (or `OPENAI_API_KEY`);
they are never sent to the browser. Geometry chat defaults to `mock://`; its
provider may be changed with `GEOMETRY_MODEL_BASE_URL`,
`GEOMETRY_MODEL_NAME`, and `GEOMETRY_MODEL_API_KEY`.

The General math model selector defaults to the open Qwen3-4B-Q8_0 baseline
and reports the profile/model used for each answer. The GRPO profile is shown
but unavailable until both environment variables are set and the endpoint is
serving a completed checkpoint. It stays disabled during training and until
you explicitly opt in after evaluation:

```bash
export GENERAL_MATH_GRPO_BASE_URL=http://127.0.0.1:8082/v1
export GENERAL_MATH_GRPO_MODEL=your-served-model-id
export GENERAL_MATH_GRPO_ENABLED=true
```

If the exported GRPO checkpoint is supported as GGUF by your local
llama.cpp build, a CPU-only server can be started after training finishes
(replace the model path with the actual exported file):

```bash
cd /data/llama-install/llama.cpp/build-cuda/bin
./llama-server \
  -m /path/to/exported-grpo-model.gguf \
  -ngl 0 -c 8192 --jinja \
  --host 127.0.0.1 --port 8082
```

Start the app with that endpoint configured in the same terminal:

```bash
GENERAL_MATH_GRPO_BASE_URL=http://127.0.0.1:8082/v1 \
GENERAL_MATH_GRPO_MODEL=your-served-model-id \
GENERAL_MATH_GRPO_ENABLED=true \
uv run --extra web python -m web_harness
```

Do not serve or select a training checkpoint during GRPO. Compare the
completed checkpoint with the open baseline on the same held-out data and
decoding settings before using it in a survey; previous evaluation notes
recorded an earlier adapter below the base model.

The OCR provider uses `GEOMETRY_OCR_BASE_URL` and `GEOMETRY_OCR_MODEL`
(defaults: `http://127.0.0.1:8081/v1` and
`Gemma-4-E4B-PrismParse-Clean-Q8_0`). Its optional key is
`GEOMETRY_OCR_API_KEY`. OCR extraction and geometry spec/proof generation
are separate model calls. With the default mock geometry provider, the page
explicitly warns that it returns a fixed sample spec instead of interpreting
the user's problem.

OCR is already connected as a separate vision API stage, but live inference
has not been tested. Fine-tuning is not needed merely to connect OCR to the
parser. First measure transcription accuracy, point-label accuracy, explicit
diagram-mark/relation accuracy, uncertainty handling, and downstream
DSL-parse acceptance on held-out Turkish geometry images. Do not place
textbook images or evaluation data in this public repository. A later OCR
handoff should return structured fields with source/provenance and uncertainty
instead of asking the parser to infer diagram facts from a prose description;
keep student correction and confirmation before verification.

A suitable first structured contract is deliberately evidence-only:

```json
{
  "verbatim_text": "A ve B bir çapın uçlarıdır.",
  "points": [
    {"label": "A", "pixel_box": [120, 80, 24, 24], "confidence": 0.98}
  ],
  "explicit_marks": [
    {
      "kind": "diameter_mark",
      "anchors": ["A", "B"],
      "pixel_box": [100, 70, 180, 40],
      "confidence": 0.91
    }
  ],
  "uncertain": []
}
```

Keep text givens distinct from visible diagram marks and do not infer a
geometric relation from approximate drawing shape alone. Let the student
correct this extraction; only then map it to DSL/claims and ask for
confirmation.

## Demo flow

For the deterministic geometry mock, enter:

> Show that a midpoint divides a segment into equal halves.

Review the parsed construction, objects, givens, and goal. Check the
confirmation box and solve; the proof steps and figure appear with verifier
statuses. The mock returns a fixed example, so it is for demonstrating the
workflow, not arbitrary geometry questions.

On General math, enter any math question and ask the model. The prompt and
answer are ephemeral. Read the visible unverified warning before presenting
the response; the geometry verifier does not check this page's work.

## Tests

Run backend/settings/provider tests without either model server:

```bash
uv run python -m pytest -q tests/test_app_settings.py tests/test_chat_provider.py \
  tests/test_web_harness.py
```

Run the browser tests (requires Chromium installed above):

```bash
uv run python -m pytest -q tests/test_web_harness_browser.py
```

The OCR integration tests use a local mock OpenAI-compatible server or an
intercepted browser request; they do not run the Gemma model. The browser tests
also check that clicking blank canvas clears proof/object highlighting.

Run everything and lint:

```bash
uv run python -m pytest -q
uv run ruff check .
```

The tests use mock providers and do not load model weights or use VRAM.
Live llama.cpp inference was not exercised for this demo while GRPO is
running; verify it manually after training stops, with the CPU-only command
above.
