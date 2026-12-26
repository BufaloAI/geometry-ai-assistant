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
    if not isinstance(app, dict) or not isinstance(provider, dict):
        raise ValueError("app config must contain [app] and [provider] tables")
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
    if not all(
        isinstance(value, str) and value.strip()
        for value in (product_name, provider_base_url, provider_model)
    ):
        raise ValueError(
            "product_name, provider base_url, and provider model must be non-empty strings"
        )
    normalized_base_url = provider_base_url.strip()
    if normalized_base_url.startswith(("http://", "https://")):
        normalized_base_url = normalized_base_url.rstrip("/")
    return AppSettings(
        product_name=product_name.strip(),
        provider_base_url=normalized_base_url,
        provider_model=provider_model.strip(),
    )
