from pathlib import Path

import pytest

from web_harness.app import create_app
from web_harness.settings import load_settings


def test_load_settings_uses_app_config_defaults_and_environment_key_only(
    tmp_path: Path,
) -> None:
    config = tmp_path / "app.toml"
    config.write_text(
        '[app]\nproduct_name = "Local Tutor"\n'
        '[provider]\nbase_url = "http://localhost:9000/v1/"\nmodel = "test-model"\n',
        encoding="utf-8",
    )

    settings = load_settings(
        config,
        environ={
            "GEOMETRY_MODEL_API_KEY": "secret-from-environment",
            "GEOMETRY_MODEL_NAME": "env-model",
        },
    )

    assert settings.product_name == "Local Tutor"
    assert settings.provider_base_url == "http://localhost:9000/v1"
    assert settings.provider_model == "env-model"
    assert not hasattr(settings, "api_key")


def test_load_settings_rejects_empty_provider_values(tmp_path: Path) -> None:
    config = tmp_path / "app.toml"
    config.write_text(
        '[app]\nproduct_name = "Tutor"\n'
        '[provider]\nbase_url = ""\nmodel = "model"\n',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="must be non-empty strings"):
        load_settings(config, environ={})


def test_load_settings_preserves_mock_provider_scheme() -> None:
    settings = load_settings(environ={})

    assert settings.provider_base_url == "mock://"


def test_app_title_uses_configured_product_name(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEOMETRY_PRODUCT_NAME", "Test Geometry Tutor")

    app = create_app(tmp_path)

    assert app.title == "Test Geometry Tutor"
