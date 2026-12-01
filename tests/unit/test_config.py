"""Pruebas de configuración."""

from __future__ import annotations

import pytest

from assignments.config import Settings, get_settings


def test_settings_reads_database_url_alias_and_defaults() -> None:
    settings = Settings(database_url="postgresql://unused")

    assert settings.app_name == "ms-asignaciones"
    assert settings.app_port == 8000
    assert settings.database_pool_size == 5
    assert settings.use_mock_vehicles is True


def test_get_settings_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://from-env")
    monkeypatch.setenv("USE_MOCK_VEHICLES", "false")

    settings = get_settings()
    assert settings.database_url == "postgresql://from-env"
    assert settings.use_mock_vehicles is False
    