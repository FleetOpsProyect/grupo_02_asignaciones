"""Pruebas de HandleSevereIncidentEventUseCase."""

from __future__ import annotations

import uuid
from datetime import date

from assignments.application.use_cases.handle_incident_event import (
    HandleSevereIncidentEventUseCase,
    SevereIncidentReportedEvent,
)
from assignments.domain.assignment import Assignment, AssignmentStatus
from tests.unit.application.fakes import (
    FakeAssignmentRepository,
    FakeDriverDirectory,
    FakeEventPublisher,
)


def _en_curso_assignment(assignment_id: uuid.UUID | None = None) -> Assignment:
    assignment = Assignment.request(
        employee_id="emp-1",
        vehicle_id="veh-1",
        driver_id="drv-1",
        vehicle_type="CAMIONETA",
        start_date=date(2026, 3, 1),
        end_date=date(2026, 3, 10),
    )
    if assignment_id is not None:
        assignment.id = assignment_id
    assignment.start()
    return assignment


def test_interrupts_the_assignment_and_publishes_interrupted_assignment_event() -> None:
    assignment = _en_curso_assignment()
    repository = FakeAssignmentRepository([assignment])
    publisher = FakeEventPublisher()
    driver_directory = FakeDriverDirectory(emails={"drv-1": "drv-1@conductores.local"})
    use_case = HandleSevereIncidentEventUseCase(repository, publisher, driver_directory)
    event = SevereIncidentReportedEvent(
        incident_id="inc-1", assignment_id=assignment.id, correlation_id="corr-1"
    )

    use_case.execute(event)

    updated = repository.get_by_id(assignment.id)
    assert updated is not None
    assert updated.status == AssignmentStatus.INTERRUMPIDA_POR_INCIDENTE
    assert publisher.interrupted == [updated]
    assert publisher.interrupted_employee_emails == ["drv-1@conductores.local"]
    assert len(repository.outbox_events) == 1
    assert repository.outbox_events[0].event_type == "interrupted_assignment_event"


def test_publishes_employee_email_as_null_when_the_driver_has_no_email_on_file() -> None:
    assignment = _en_curso_assignment()
    repository = FakeAssignmentRepository([assignment])
    publisher = FakeEventPublisher()
    driver_directory = FakeDriverDirectory()
    use_case = HandleSevereIncidentEventUseCase(repository, publisher, driver_directory)
    event = SevereIncidentReportedEvent(incident_id="inc-1", assignment_id=assignment.id)

    use_case.execute(event)

    assert publisher.interrupted_employee_emails == [None]


def test_publishes_employee_email_as_null_when_conductores_is_unavailable() -> None:
    assignment = _en_curso_assignment()
    repository = FakeAssignmentRepository([assignment])
    publisher = FakeEventPublisher()
    driver_directory = FakeDriverDirectory(unavailable=True)
    use_case = HandleSevereIncidentEventUseCase(repository, publisher, driver_directory)
    event = SevereIncidentReportedEvent(incident_id="inc-1", assignment_id=assignment.id)

    use_case.execute(event)

    updated = repository.get_by_id(assignment.id)
    assert updated is not None
    assert updated.status == AssignmentStatus.INTERRUMPIDA_POR_INCIDENTE
    assert publisher.interrupted_employee_emails == [None]


def test_ignores_an_event_for_an_assignment_that_does_not_exist() -> None:
    repository = FakeAssignmentRepository([])
    publisher = FakeEventPublisher()
    use_case = HandleSevereIncidentEventUseCase(repository, publisher, FakeDriverDirectory())
    event = SevereIncidentReportedEvent(incident_id="inc-1", assignment_id=uuid.uuid4())

    use_case.execute(event)

    assert publisher.interrupted == []
    assert repository.outbox_events == []


def test_ignores_an_event_for_an_assignment_that_is_not_en_curso() -> None:
    assignment = Assignment.request(
        employee_id="emp-1",
        vehicle_id="veh-1",
        driver_id="drv-1",
        vehicle_type="CAMIONETA",
        start_date=date(2026, 3, 1),
        end_date=date(2026, 3, 10),
    )
    repository = FakeAssignmentRepository([assignment])
    publisher = FakeEventPublisher()
    use_case = HandleSevereIncidentEventUseCase(repository, publisher, FakeDriverDirectory())
    event = SevereIncidentReportedEvent(incident_id="inc-1", assignment_id=assignment.id)

    use_case.execute(event)

    assert publisher.interrupted == []
    updated = repository.get_by_id(assignment.id)
    assert updated is not None
    assert updated.status == AssignmentStatus.PENDIENTE
