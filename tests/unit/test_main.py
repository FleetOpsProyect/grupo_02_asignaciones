"""Pruebas del cableado de la aplicación."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from assignments.adapters.inbound.messaging import SqsEventConsumer
from assignments.adapters.outbound.http_clients import (
    HttpDriverDirectory,
    HttpVehicleDirectory,
    StubVehicleDirectory,
    UnconfiguredDirectory,
)
from assignments.config import Settings
from assignments.main import (
    _build_driver_directory,
    _build_event_consumers,
    _build_outbox_publisher,
    _build_token_provider,
    _build_vehicle_directory,
    create_app,
)
from tests.unit.application.fakes import (
    FakeAssignmentRepository,
    FakeDriverDirectory,
    FakeVehicleBlockRepository,
    FakeVehicleDirectory,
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


def test_vehicle_directory_prefers_the_direct_vehicles_base_url() -> None:
    settings = Settings(
        database_url="postgresql://unused",
        api_gate_way_url="https://gw.example.com",
        vehicles_base_url="http://3.128.89.205:8085",
        vehicles_api_key="fake-api-key-123",
        use_mock_vehicles=False,
    )

    vehicle_directory = _build_vehicle_directory(settings)

    assert isinstance(vehicle_directory, HttpVehicleDirectory)
    assert vehicle_directory._base_url == "http://3.128.89.205:8085"
    assert vehicle_directory._api_key == "fake-api-key-123"
    assert vehicle_directory._token_provider is None


def test_build_token_provider_returns_none_without_full_cognito_credentials() -> None:
    assert _build_token_provider(Settings(database_url="postgresql://unused")) is None

    partial = Settings(
        database_url="postgresql://unused",
        cognito_client_id="client-1",
        cognito_username="admin1",
    )
    assert _build_token_provider(partial) is None


def test_build_token_provider_builds_a_cognito_provider_with_full_credentials() -> None:
    settings = Settings(
        database_url="postgresql://unused",
        cognito_client_id="client-1",
        cognito_username="admin1",
        cognito_password="secret-1",
    )

    provider = _build_token_provider(settings)

    assert provider is not None
    assert provider.__class__.__name__ == "CognitoM2MTokenProvider"


def test_directory_builders_attach_a_token_provider_when_cognito_is_configured() -> None:
    settings = Settings(
        database_url="postgresql://unused",
        api_gate_way_url="https://gw.example.com",
        use_mock_vehicles=False,
        cognito_client_id="client-1",
        cognito_username="admin1",
        cognito_password="secret-1",
    )

    vehicle_directory = _build_vehicle_directory(settings)
    driver_directory = _build_driver_directory(settings)

    assert isinstance(vehicle_directory, HttpVehicleDirectory)
    assert isinstance(driver_directory, HttpDriverDirectory)
    assert vehicle_directory._token_provider is not None
    assert driver_directory._token_provider is not None


def test_build_outbox_publisher_returns_none_without_topic_arn() -> None:
    settings = Settings(database_url="postgresql://unused")

    assert _build_outbox_publisher(settings, MagicMock()) is None


def test_build_outbox_publisher_builds_one_when_topic_arn_is_set() -> None:
    settings = Settings(
        database_url="postgresql://unused",
        sns_topic_arn="arn:aws:sns:us-east-2:292759602254:fleetops_assignment_events",
    )

    with patch("assignments.adapters.outbound.messaging.sns_outbox_publisher.boto3"):
        publisher = _build_outbox_publisher(settings, MagicMock())

    assert publisher is not None
    assert publisher.__class__.__name__ == "SnsOutboxPublisher"


def test_build_event_consumers_returns_nothing_without_any_queue_url() -> None:
    settings = Settings(
        database_url="postgresql://unused",
        sqs_incident_queue_url=None,
        sqs_routes_queue_url=None,
        sqs_vehicles_queue_url=None,
    )

    with patch("assignments.adapters.inbound.messaging.sqs_event_consumer.boto3"):
        consumers = _build_event_consumers(
            settings,
            FakeAssignmentRepository(),
            FakeDriverDirectory(),
            FakeVehicleDirectory(),
            FakeVehicleBlockRepository(),
            MagicMock(),
        )

    assert consumers == []


def test_build_event_consumers_builds_only_the_configured_queues() -> None:
    settings = Settings(
        database_url="postgresql://unused",
        sqs_incident_queue_url="https://sqs.us-east-2.amazonaws.com/123456789012/incident_queue",
        sqs_routes_queue_url="https://sqs.us-east-2.amazonaws.com/123456789012/routes_queue",
    )

    with patch("assignments.adapters.inbound.messaging.sqs_event_consumer.boto3"):
        consumers = _build_event_consumers(
            settings,
            FakeAssignmentRepository(),
            FakeDriverDirectory(),
            FakeVehicleDirectory(),
            FakeVehicleBlockRepository(),
            MagicMock(),
        )

    assert len(consumers) == 2
    assert all(isinstance(consumer, SqsEventConsumer) for consumer in consumers)
    assert consumers[0]._queue_url == settings.sqs_incident_queue_url
    assert consumers[1]._queue_url == settings.sqs_routes_queue_url
