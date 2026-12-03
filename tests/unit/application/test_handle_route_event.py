"""Pruebas de HandleRouteEventUseCase."""

from __future__ import annotations

import uuid
from datetime import date

from assignments.application.use_cases.handle_route_event import (
    HandleRouteEventUseCase,
    RouteEvent,
)
from assignments.domain.assignment import Assignment, AssignmentStatus
from tests.unit.application.fakes import FakeAssignmentRepository


def _pending_assignment() -> Assignment:
    return Assignment.request(
        employee_id="emp-1",
        vehicle_id="veh-1",
        driver_id="drv-1",
        vehicle_type="CAMIONETA",
        start_date=date(2026, 3, 1),
        end_date=date(2026, 3, 10),
    )


def test_route_started_event_moves_a_pending_assignment_to_en_curso() -> None:
    assignment = _pending_assignment()
    repository = FakeAssignmentRepository([assignment])
    use_case = HandleRouteEventUseCase(repository)
    event = RouteEvent(event_type="route_started_event", assignment_id=assignment.id)

    use_case.execute(event)

    updated = repository.get_by_id(assignment.id)
    assert updated is not None
    assert updated.status == AssignmentStatus.EN_CURSO


def test_route_completed_event_with_completed_status_finishes_the_assignment() -> None:
    assignment = _pending_assignment()
    assignment.start()
    repository = FakeAssignmentRepository([assignment])
    use_case = HandleRouteEventUseCase(repository)
    event = RouteEvent(
        event_type="route_completed_event", assignment_id=assignment.id, route_status="COMPLETED"
    )

    use_case.execute(event)

    updated = repository.get_by_id(assignment.id)
    assert updated is not None
    assert updated.status == AssignmentStatus.FINALIZADA


def test_route_completed_event_with_interrupted_status_also_finishes_the_assignment() -> None:
    """route_completed_event unifica COMPLETED e INTERRUPTED: ambos cierran con
    finish(); INTERRUMPIDA_POR_INCIDENTE queda reservado para incidentes."""
    assignment = _pending_assignment()
    assignment.start()
    repository = FakeAssignmentRepository([assignment])
    use_case = HandleRouteEventUseCase(repository)
    event = RouteEvent(
        event_type="route_completed_event", assignment_id=assignment.id, route_status="INTERRUPTED"
    )

    use_case.execute(event)

    updated = repository.get_by_id(assignment.id)
    assert updated is not None
    assert updated.status == AssignmentStatus.FINALIZADA


def test_ignores_an_event_for_an_assignment_that_does_not_exist() -> None:
    repository = FakeAssignmentRepository([])
    use_case = HandleRouteEventUseCase(repository)
    event = RouteEvent(event_type="route_started_event", assignment_id=uuid.uuid4())

    use_case.execute(event)  # no debe lanzar


def test_ignores_route_started_event_for_an_assignment_already_en_curso() -> None:
    assignment = _pending_assignment()
    assignment.start()
    repository = FakeAssignmentRepository([assignment])
    use_case = HandleRouteEventUseCase(repository)
    event = RouteEvent(event_type="route_started_event", assignment_id=assignment.id)

    use_case.execute(event)  # entrega duplicada: no debe lanzar ni cambiar nada

    updated = repository.get_by_id(assignment.id)
    assert updated is not None
    assert updated.status == AssignmentStatus.EN_CURSO
