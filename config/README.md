# App configuration

`app.toml` configures the product title, geometry chat provider, separate
General math endpoint, and separate geometry vision OCR endpoint. Provider API
keys are read only from environment variables; never put keys in this file.

The General math page defaults to the open Qwen3-4B-Q8_0 model at
`http://127.0.0.1:8080/v1`. The UI labels the selected model and keeps this
baseline as the default. Configure the second, GRPO-trained profile only after
its checkpoint is ready and exposed by an OpenAI-compatible server:

```bash
export GENERAL_MATH_GRPO_BASE_URL=http://127.0.0.1:8082/v1
export GENERAL_MATH_GRPO_MODEL=your-served-model-id
```

Both values are required; until configured, the GRPO option is visible but
unavailable. It also remains disabled until explicitly enabled **after
training and checkpoint evaluation**:

```bash
export GENERAL_MATH_GRPO_ENABLED=true
```

The optional baseline key is `GENERAL_MATH_API_KEY`; the GRPO profile uses
`GENERAL_MATH_GRPO_API_KEY`. Either can fall back to `OPENAI_API_KEY`. Keep
credentials in the server environment, never this file.

Geometry image OCR defaults to `http://127.0.0.1:8081/v1` and model
`Gemma-4-E4B-PrismParse-Clean-Q8_0`. Override with `GEOMETRY_OCR_BASE_URL` and
`GEOMETRY_OCR_MODEL`; an optional service key comes from
`GEOMETRY_OCR_API_KEY`. See [web_harness/README.md](../web_harness/README.md)
for the CPU-only llama.cpp server command and image workflow.

The site has English and Turkish UI locales. OCR does not currently require
fine-tuning just to connect it to the parser. First evaluate the configured
vision model on a held-out set of Turkish geometry images; see the web-harness
README for a suggested extraction format and evaluation checklist.

From the repository root, test configuration handling with:

```bash
uv run python -m pytest -q tests/test_app_settings.py
uv run ruff check .
```
