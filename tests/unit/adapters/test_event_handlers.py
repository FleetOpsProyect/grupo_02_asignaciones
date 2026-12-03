"""Pruebas de los traductores de mensaje crudo -> caso de uso (adapters inbound)."""

from __future__ import annotations

import uuid
from unittest.mock import MagicMock

from assignments.adapters.inbound.messaging.incident_event_handler import (
    build_incident_event_handler,
)
from assignments.adapters.inbound.messaging.route_event_handler import build_route_event_handler
from assignments.adapters.inbound.messaging.vehicle_event_handler import build_vehicle_event_handler
from assignments.application.use_cases.handle_incident_event import SevereIncidentReportedEvent
from assignments.application.use_cases.handle_route_event import RouteEvent
from assignments.application.use_cases.handle_vehicle_status_event import VehicleStatusChangedEvent

_ASSIGNMENT_ID = uuid.uuid4()


def test_incident_handler_translates_a_valid_message() -> None:
    use_case = MagicMock()
    handler = build_incident_event_handler(use_case)
    body = {
        "event_type": "severe_incident_reported_event",
        "correlation_id": "corr-1",
        "data": {"incident_id": "inc-1", "assignment_id": str(_ASSIGNMENT_ID)},
    }

    handler(body)

    use_case.execute.assert_called_once_with(
        SevereIncidentReportedEvent(
            incident_id="inc-1", assignment_id=_ASSIGNMENT_ID, correlation_id="corr-1"
        )
    )


def test_incident_handler_ignores_an_unexpected_event_type() -> None:
    use_case = MagicMock()
    handler = build_incident_event_handler(use_case)

    handler({"event_type": "otro_evento", "data": {}})

    use_case.execute.assert_not_called()


def test_incident_handler_ignores_a_message_with_missing_fields() -> None:
    use_case = MagicMock()
    handler = build_incident_event_handler(use_case)

    handler({"event_type": "severe_incident_reported_event", "data": {}})

    use_case.execute.assert_not_called()


def test_route_handler_translates_route_started_event() -> None:
    use_case = MagicMock()
    handler = build_route_event_handler(use_case)
    body = {"event_type": "route_started_event", "data": {"assignment_id": str(_ASSIGNMENT_ID)}}

    handler(body)

    use_case.execute.assert_called_once_with(
        RouteEvent(
            event_type="route_started_event", assignment_id=_ASSIGNMENT_ID, route_status=None
        )
    )


def test_route_handler_translates_route_completed_event_with_status() -> None:
    use_case = MagicMock()
    handler = build_route_event_handler(use_case)
    body = {
        "event_type": "route_completed_event",
        "data": {"assignment_id": str(_ASSIGNMENT_ID), "route_status": "INTERRUPTED"},
    }

    handler(body)

    use_case.execute.assert_called_once_with(
        RouteEvent(
            event_type="route_completed_event",
            assignment_id=_ASSIGNMENT_ID,
            route_status="INTERRUPTED",
        )
    )


def test_route_handler_ignores_an_unexpected_event_type() -> None:
    use_case = MagicMock()
    handler = build_route_event_handler(use_case)

    handler({"event_type": "otro_evento", "data": {}})

    use_case.execute.assert_not_called()


def test_vehicle_handler_translates_a_valid_message() -> None:
    use_case = MagicMock()
    handler = build_vehicle_event_handler(use_case)
    body = {
        "event_type": "vehicle_status_changed_event",
        "data": {"vehicle_id": "veh-1", "is_assignable": False},
    }

    handler(body)

    use_case.execute.assert_called_once_with(
        VehicleStatusChangedEvent(vehicle_id="veh-1", is_assignable=False)
    )


def test_vehicle_handler_ignores_a_message_with_missing_fields() -> None:
    use_case = MagicMock()
    handler = build_vehicle_event_handler(use_case)

    handler({"event_type": "vehicle_status_changed_event", "data": {"vehicle_id": "veh-1"}})

    use_case.execute.assert_not_called()
