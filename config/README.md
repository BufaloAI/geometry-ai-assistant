# App configuration

`app.toml` configures the product title, geometry chat provider, separate
General math endpoint, and separate geometry vision OCR endpoint. Provider API
keys are read only from environment variables; never put keys in this file.

The General math defaults target the local llama.cpp server:
`http://127.0.0.1:8080/v1`, model `Qwen3-4B-Q8_0`. Override them with
`GENERAL_MATH_BASE_URL` and `GENERAL_MATH_MODEL`. Set an optional remote
provider key as `GENERAL_MATH_API_KEY`.

Geometry image OCR defaults to `http://127.0.0.1:8081/v1` and model
`Gemma-4-E4B-PrismParse-Clean-Q8_0`. Override with `GEOMETRY_OCR_BASE_URL` and
`GEOMETRY_OCR_MODEL`; an optional service key comes from
`GEOMETRY_OCR_API_KEY`. See [web_harness/README.md](../web_harness/README.md)
for the CPU-only llama.cpp server command and image workflow.

From the repository root, test configuration handling with:

```bash
uv run python -m pytest -q tests/test_app_settings.py
uv run ruff check .
```
