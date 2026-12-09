"""Pruebas de AssignmentEventFactory: arma el evento, no lo publica."""

from __future__ import annotations

from datetime import date

import pytest

from assignments.adapters.outbound.messaging import AssignmentEventFactory
from assignments.domain.assignment import Assignment

_MODULE = "assignments.adapters.outbound.messaging.event_publisher"


def _assignment() -> Assignment:
    return Assignment.request(
        employee_id="emp-1",
        vehicle_id="veh-1",
        driver_id="drv-1",
        vehicle_type="CAMIONETA",
        start_date=date(2026, 3, 1),
        end_date=date(2026, 3, 5),
    )


def test_assignment_created_builds_the_standard_envelope(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(f"{_MODULE}.get_correlation_id", lambda: "corr-1")
    assignment = _assignment()
    factory = AssignmentEventFactory()

    event = factory.assignment_created(assignment)

    assert event.event_type == "assignment_created_event"
    assert event.payload["event_id"] == str(event.id)
    assert event.payload["event_type"] == "assignment_created_event"
    assert event.payload["source"] == "assignment"
    assert event.payload["correlation_id"] == "corr-1"
    assert event.payload["data"] == {
        "assignment_id": str(assignment.id),
        "vehicle_id": "veh-1",
        "driver_id": "drv-1",
        "requester": "emp-1",
        "expected_start_date": "2026-03-01",
        "expected_end_date": "2026-03-05",
        "origin": None,
        "destination": None,
    }


def test_assignment_created_generates_a_correlation_id_when_there_is_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(f"{_MODULE}.get_correlation_id", lambda: None)
    monkeypatch.setattr(f"{_MODULE}.generate_correlation_id", lambda: "generated-1")
    factory = AssignmentEventFactory()

    event = factory.assignment_created(_assignment())

    assert event.payload["correlation_id"] == "generated-1"


def test_interrupted_assignment_builds_the_standard_envelope() -> None:
    assignment = _assignment()
    assignment.start()
    assignment.interrupt()
    factory = AssignmentEventFactory()

    event = factory.interrupted_assignment(
        assignment,
        incident_id="inc-1",
        reassignment_result="AUTOMATIC_FAILED",
        correlation_id="corr-2",
    )

    assert event.event_type == "interrupted_assignment_event"
    assert event.payload["event_id"] == str(event.id)
    assert event.payload["event_type"] == "interrupted_assignment_event"
    assert event.payload["source"] == "assignment"
    assert event.payload["correlation_id"] == "corr-2"
    assert event.payload["data"] == {
        "assignment_id": str(assignment.id),
        "vehicle_id": "veh-1",
        "driver_id": "drv-1",
        "employee_id": "emp-1",
        "employee_email": None,
        "incident_id": "inc-1",
        "reassignment_result": "AUTOMATIC_FAILED",
        "new_assignment_id": None,
    }


def test_interrupted_assignment_includes_the_employee_email_when_given() -> None:
    assignment = _assignment()
    assignment.start()
    assignment.interrupt()
    factory = AssignmentEventFactory()

    event = factory.interrupted_assignment(
        assignment,
        incident_id="inc-1",
        reassignment_result="AUTOMATIC_FAILED",
        employee_email="drv-1@conductores.local",
    )

    assert event.payload["data"]["employee_email"] == "drv-1@conductores.local"


def test_interrupted_assignment_falls_back_to_the_request_correlation_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(f"{_MODULE}.get_correlation_id", lambda: "corr-from-context")
    assignment = _assignment()
    assignment.start()
    assignment.interrupt()
    factory = AssignmentEventFactory()

    event = factory.interrupted_assignment(
        assignment, incident_id="inc-1", reassignment_result="AUTOMATIC_FAILED"
    )

    assert event.payload["correlation_id"] == "corr-from-context"
