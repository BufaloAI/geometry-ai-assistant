"""Application settings loaded from the local TOML file and environment."""

from dataclasses import dataclass
import os
from pathlib import Path
import tomllib


_DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "config" / "app.toml"


@dataclass(frozen=True)
class AppSettings:
    product_name: str
    provider_base_url: str
    provider_model: str
    general_math_base_url: str
    general_math_model: str
    general_math_grpo_base_url: str | None
    general_math_grpo_model: str | None
    general_math_grpo_enabled: bool
    geometry_ocr_base_url: str
    geometry_ocr_model: str


def load_settings(
    config_path: str | Path = _DEFAULT_CONFIG,
    *,
    environ: dict[str, str] | None = None,
) -> AppSettings:
    """Load display/provider settings; API keys are read only from the environment."""
    env = os.environ if environ is None else environ
    path = Path(config_path)
    try:
        with path.open("rb") as handle:
            raw = tomllib.load(handle)
    except OSError as error:
        raise ValueError(f"cannot read app config {path}: {error}") from error
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"invalid app config {path}: {error}") from error

    app = raw.get("app", {})
    provider = raw.get("provider", {})
    general_math = raw.get("general_math", {})
    geometry_ocr = raw.get("geometry_ocr", {})
    if not all(
        isinstance(table, dict)
        for table in (app, provider, general_math, geometry_ocr)
    ):
        raise ValueError(
            "app config tables must be valid [app], [provider], [general_math], "
            "and [geometry_ocr] tables"
        )
    product_name = env.get(
        "GEOMETRY_PRODUCT_NAME",
        app.get("product_name", "BufaloAI Turkish Mathematics Expert"),
    )
    provider_base_url = env.get(
        "GEOMETRY_MODEL_BASE_URL",
        provider.get("base_url", "mock://"),
    )
    provider_model = env.get(
        "GEOMETRY_MODEL_NAME",
        provider.get("model", "geometry-assistant"),
    )
    general_math_base_url = env.get(
        "GENERAL_MATH_BASE_URL",
        general_math.get("base_url", "http://127.0.0.1:8080/v1"),
    )
    general_math_model = env.get(
        "GENERAL_MATH_MODEL",
        general_math.get("model", "Qwen3-4B-Q8_0"),
    )
    general_math_grpo_base_url = env.get(
        "GENERAL_MATH_GRPO_BASE_URL",
        general_math.get("grpo_base_url", ""),
    )
    general_math_grpo_model = env.get(
        "GENERAL_MATH_GRPO_MODEL",
        general_math.get("grpo_model", ""),
    )
    general_math_grpo_enabled_value = env.get(
        "GENERAL_MATH_GRPO_ENABLED",
        general_math.get("grpo_enabled", False),
    )
    geometry_ocr_base_url = env.get(
        "GEOMETRY_OCR_BASE_URL",
        geometry_ocr.get("base_url", "http://127.0.0.1:8081/v1"),
    )
    geometry_ocr_model = env.get(
        "GEOMETRY_OCR_MODEL",
        geometry_ocr.get("model", "Gemma-4-E4B-PrismParse-Clean-Q8_0"),
    )
    if not all(
        isinstance(value, str) and value.strip()
        for value in (
            product_name,
            provider_base_url,
            provider_model,
            general_math_base_url,
            general_math_model,
            geometry_ocr_base_url,
            geometry_ocr_model,
        )
    ):
        raise ValueError(
            "product_name and provider/general_math/geometry_ocr base_url and "
            "model values must be non-empty strings"
        )
    normalized_base_url = provider_base_url.strip()
    if normalized_base_url.startswith(("http://", "https://")):
        normalized_base_url = normalized_base_url.rstrip("/")
    normalized_general_math_base_url = general_math_base_url.strip()
    if not normalized_general_math_base_url.startswith(("http://", "https://")):
        raise ValueError("general_math base_url must use http(s)")
    normalized_general_math_base_url = normalized_general_math_base_url.rstrip("/")
    if not isinstance(general_math_grpo_base_url, str) or not isinstance(
        general_math_grpo_model, str
    ):
        raise ValueError("general_math GRPO base_url and model must be strings")
    normalized_general_math_grpo_base_url = general_math_grpo_base_url.strip()
    normalized_general_math_grpo_model = general_math_grpo_model.strip()
    if isinstance(general_math_grpo_enabled_value, bool):
        general_math_grpo_enabled = general_math_grpo_enabled_value
    elif isinstance(general_math_grpo_enabled_value, str):
        normalized_enabled = general_math_grpo_enabled_value.strip().lower()
        if normalized_enabled not in {"true", "false"}:
            raise ValueError("general_math GRPO enabled must be true or false")
        general_math_grpo_enabled = normalized_enabled == "true"
    else:
        raise ValueError("general_math GRPO enabled must be a boolean")
    if bool(normalized_general_math_grpo_base_url) != bool(
        normalized_general_math_grpo_model
    ):
        raise ValueError(
            "general_math GRPO base_url and model must be configured together"
        )
    if normalized_general_math_grpo_base_url:
        if not normalized_general_math_grpo_base_url.startswith(
            ("http://", "https://")
        ):
            raise ValueError("general_math GRPO base_url must use http(s)")
        normalized_general_math_grpo_base_url = (
            normalized_general_math_grpo_base_url.rstrip("/")
        )
    else:
        normalized_general_math_grpo_base_url = None
        normalized_general_math_grpo_model = None
    if general_math_grpo_enabled and normalized_general_math_grpo_base_url is None:
        raise ValueError(
            "general_math GRPO cannot be enabled without its base_url and model"
        )
    normalized_geometry_ocr_base_url = geometry_ocr_base_url.strip()
    if not normalized_geometry_ocr_base_url.startswith(("http://", "https://")):
        raise ValueError("geometry_ocr base_url must use http(s)")
    normalized_geometry_ocr_base_url = normalized_geometry_ocr_base_url.rstrip("/")
    return AppSettings(
        product_name=product_name.strip(),
        provider_base_url=normalized_base_url,
        provider_model=provider_model.strip(),
        general_math_base_url=normalized_general_math_base_url,
        general_math_model=general_math_model.strip(),
        general_math_grpo_base_url=normalized_general_math_grpo_base_url,
        general_math_grpo_model=normalized_general_math_grpo_model,
        general_math_grpo_enabled=general_math_grpo_enabled,
        geometry_ocr_base_url=normalized_geometry_ocr_base_url,
        geometry_ocr_model=geometry_ocr_model.strip(),
    )
