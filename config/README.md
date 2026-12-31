# App configuration

`app.toml` configures the product title, geometry chat provider, and separate
General math model endpoint. Provider API keys are read only from environment
variables; never put keys in this file.

The General math defaults target the local llama.cpp server:
`http://127.0.0.1:8080/v1`, model `Qwen3-4B-Q8_0`. Override them with
`GENERAL_MATH_BASE_URL` and `GENERAL_MATH_MODEL`. Set an optional remote
provider key as `GENERAL_MATH_API_KEY`.

From the repository root, test configuration handling with:

```bash
uv run python -m pytest -q tests/test_app_settings.py
uv run ruff check .
```
