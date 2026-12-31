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
    assert settings.general_math_base_url == "http://127.0.0.1:8080/v1"
    assert settings.general_math_model == "Qwen3-4B-Q8_0"
    assert settings.general_math_grpo_base_url is None
    assert settings.general_math_grpo_model is None
    assert settings.general_math_grpo_enabled is False
    assert settings.geometry_ocr_base_url == "http://127.0.0.1:8081/v1"
    assert settings.geometry_ocr_model == "Gemma-4-E4B-PrismParse-Clean-Q8_0"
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
    assert settings.general_math_base_url == "http://127.0.0.1:8080/v1"
    assert settings.geometry_ocr_base_url == "http://127.0.0.1:8081/v1"


def test_load_settings_reads_general_math_provider_overrides(
    tmp_path: Path,
) -> None:
    config = tmp_path / "app.toml"
    config.write_text(
        '[app]\nproduct_name = "Tutor"\n'
        '[provider]\nbase_url = "mock://"\nmodel = "geometry"\n'
        '[general_math]\nbase_url = "http://localhost:9000/v1/"\n'
        'model = "general-math"\n'
        '[geometry_ocr]\nbase_url = "http://localhost:9001/v1"\n'
        'model = "vision-model"\n',
        encoding="utf-8",
    )

    settings = load_settings(
        config,
        environ={
            "GENERAL_MATH_BASE_URL": "http://127.0.0.1:8080/v1/",
            "GENERAL_MATH_MODEL": "local-llama",
            "GEOMETRY_OCR_BASE_URL": "http://127.0.0.1:8081/v1/",
            "GEOMETRY_OCR_MODEL": "local-vision",
        },
    )

    assert settings.general_math_base_url == "http://127.0.0.1:8080/v1"
    assert settings.general_math_model == "local-llama"
    assert settings.general_math_grpo_base_url is None
    assert settings.general_math_grpo_model is None
    assert settings.general_math_grpo_enabled is False
    assert settings.geometry_ocr_base_url == "http://127.0.0.1:8081/v1"
    assert settings.geometry_ocr_model == "local-vision"


def test_load_settings_reads_and_normalizes_grpo_profile(
    tmp_path: Path,
) -> None:
    config = tmp_path / "app.toml"
    config.write_text(
        '[app]\nproduct_name = "Tutor"\n'
        '[provider]\nbase_url = "mock://"\nmodel = "geometry"\n'
        '[general_math]\nbase_url = "http://localhost:8080/v1"\n'
        'model = "open-model"\n'
        'grpo_base_url = "http://localhost:8082/v1/"\n'
        'grpo_model = "trained-checkpoint"\n',
        encoding="utf-8",
    )

    settings = load_settings(
        config,
        environ={"GENERAL_MATH_GRPO_ENABLED": "true"},
    )

    assert settings.general_math_grpo_base_url == "http://localhost:8082/v1"
    assert settings.general_math_grpo_model == "trained-checkpoint"
    assert settings.general_math_grpo_enabled is True


def test_load_settings_rejects_incomplete_grpo_profile(
    tmp_path: Path,
) -> None:
    config = tmp_path / "app.toml"
    config.write_text(
        '[app]\nproduct_name = "Tutor"\n'
        '[provider]\nbase_url = "mock://"\nmodel = "geometry"\n'
        '[general_math]\ngrpo_base_url = "http://localhost:8082/v1"\n',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="must be configured together"):
        load_settings(config, environ={})


def test_load_settings_cannot_enable_unconfigured_grpo_profile() -> None:
    with pytest.raises(ValueError, match="cannot be enabled without"):
        load_settings(environ={"GENERAL_MATH_GRPO_ENABLED": "true"})


def test_app_title_uses_configured_product_name(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEOMETRY_PRODUCT_NAME", "Test Geometry Tutor")

    app = create_app(tmp_path)

    assert app.title == "Test Geometry Tutor"
