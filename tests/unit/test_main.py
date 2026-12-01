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
from assignments.main import (
    _build_driver_directory,
    _build_token_provider,
    _build_vehicle_directory,
    create_app,
)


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


def test_build_token_provider_returns_none_without_full_cognito_credentials() -> None:
    assert _build_token_provider(Settings(database_url="postgresql://unused")) is None

    partial = Settings(
        database_url="postgresql://unused",
        cognito_token_url="https://auth.example.com/oauth2/token",
        cognito_client_id="client-1",
    )
    assert _build_token_provider(partial) is None


def test_build_token_provider_builds_a_cognito_provider_with_full_credentials() -> None:
    settings = Settings(
        database_url="postgresql://unused",
        cognito_token_url="https://auth.example.com/oauth2/token",
        cognito_client_id="client-1",
        cognito_client_secret="secret-1",
        cognito_scope="fleetops-api/read",
    )

    provider = _build_token_provider(settings)

    assert provider is not None
    assert provider.__class__.__name__ == "CognitoM2MTokenProvider"


def test_directory_builders_attach_a_token_provider_when_cognito_is_configured() -> None:
    settings = Settings(
        database_url="postgresql://unused",
        api_gate_way_url="https://gw.example.com",
        use_mock_vehicles=False,
        cognito_token_url="https://auth.example.com/oauth2/token",
        cognito_client_id="client-1",
        cognito_client_secret="secret-1",
    )

    vehicle_directory = _build_vehicle_directory(settings)
    driver_directory = _build_driver_directory(settings)

    assert isinstance(vehicle_directory, HttpVehicleDirectory)
    assert isinstance(driver_directory, HttpDriverDirectory)
    assert vehicle_directory._token_provider is not None
    assert driver_directory._token_provider is not None
