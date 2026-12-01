"""Pruebas del cableado de la aplicación."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from assignments.adapters.outbound.http_clients import (
    HttpDriverDirectory,
    HttpVehicleDirectory,
    StubVehicleDirectory,
    UnconfiguredDirectory,
)
from assignments.config import Settings
from assignments.main import _build_driver_directory, _build_vehicle_directory, create_app


def test_create_app_builds_database_and_cache_checks_when_not_injected() -> None:
    settings = Settings(database_url="postgresql://unused", redis_url="redis://cache")
    database_check = MagicMock(name="database_check")
    cache_check = MagicMock(name="cache_check")
    engine = MagicMock(name="engine")
    redis_client = MagicMock(name="redis_client")

    with (
        patch("assignments.main.build_engine", return_value=engine) as build_engine,
        patch(
            "assignments.main.build_database_health_check",
            return_value=database_check,
        ) as build_database_check,
        patch("assignments.main.build_redis_client", return_value=redis_client),
        patch("assignments.main.build_cache_health_check", return_value=cache_check),
    ):
        app = create_app(settings=settings)

    build_engine.assert_called_once_with(settings)
    build_database_check.assert_called_once_with(engine)
    assert app.config["READINESS_CHECKS"] == [database_check, cache_check]


def test_create_app_omits_unconfigured_cache_check() -> None:
    settings = Settings(database_url="postgresql://unused")
    database_check = MagicMock(name="database_check")

    with (
        patch("assignments.main.build_engine"),
        patch("assignments.main.build_database_health_check", return_value=database_check),
        patch("assignments.main.build_redis_client", return_value=None),
        patch("assignments.main.build_cache_health_check", return_value=None),
    ):
        app = create_app(settings=settings)

    assert app.config["READINESS_CHECKS"] == [database_check]


def test_directory_builders_mock_only_vehicles_when_enabled() -> None:
    with_gateway = Settings(
        database_url="postgresql://unused",
        api_gate_way_url="https://gw.example.com",
        use_mock_vehicles=True,
    )
    assert isinstance(_build_vehicle_directory(with_gateway), StubVehicleDirectory)
    assert isinstance(_build_driver_directory(with_gateway), HttpDriverDirectory)

    real_both = Settings(
        database_url="postgresql://unused",
        api_gate_way_url="https://gw.example.com",
        use_mock_vehicles=False,
    )
    assert isinstance(_build_vehicle_directory(real_both), HttpVehicleDirectory)
    assert isinstance(_build_driver_directory(real_both), HttpDriverDirectory)

    unconfigured = Settings(
        database_url="postgresql://unused",
        api_gate_way_url=None,
        use_mock_vehicles=False,
    )
    assert isinstance(_build_vehicle_directory(unconfigured), UnconfiguredDirectory)
    assert isinstance(_build_driver_directory(unconfigured), UnconfiguredDirectory)
