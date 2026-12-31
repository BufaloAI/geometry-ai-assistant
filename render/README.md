# SVG rendering

`svg.py` renders deterministic, stable-ID SVG figures from geometry objects,
problem display metadata, and proof draw operations.

From the repository root, run renderer tests and lint with:

```bash
uv run python -m pytest -q tests/test_svg_renderer.py \
  tests/test_web_harness.py
uv run ruff check .
```
