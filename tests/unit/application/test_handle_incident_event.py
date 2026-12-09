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
    FakeVehicleBlockRepository,
    FakeVehicleDirectory,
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


def _use_case(
    repository: FakeAssignmentRepository,
    publisher: FakeEventPublisher,
    driver_directory: FakeDriverDirectory | None = None,
    vehicle_directory: FakeVehicleDirectory | None = None,
    vehicle_block_repository: FakeVehicleBlockRepository | None = None,
) -> HandleSevereIncidentEventUseCase:
    return HandleSevereIncidentEventUseCase(
        repository,
        publisher,
        driver_directory or FakeDriverDirectory(),
        vehicle_directory or FakeVehicleDirectory(),
        vehicle_block_repository or FakeVehicleBlockRepository(),
    )


def test_interrupts_the_assignment_and_publishes_interrupted_assignment_event() -> None:
    assignment = _en_curso_assignment()
    repository = FakeAssignmentRepository([assignment])
    publisher = FakeEventPublisher()
    driver_directory = FakeDriverDirectory(emails={"drv-1": "drv-1@conductores.local"})
    use_case = _use_case(repository, publisher, driver_directory=driver_directory)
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
    use_case = _use_case(repository, publisher)
    event = SevereIncidentReportedEvent(incident_id="inc-1", assignment_id=assignment.id)

    use_case.execute(event)

    assert publisher.interrupted_employee_emails == [None]


def test_publishes_employee_email_as_null_when_conductores_is_unavailable() -> None:
    assignment = _en_curso_assignment()
    repository = FakeAssignmentRepository([assignment])
    publisher = FakeEventPublisher()
    driver_directory = FakeDriverDirectory(unavailable=True)
    use_case = _use_case(repository, publisher, driver_directory=driver_directory)
    event = SevereIncidentReportedEvent(incident_id="inc-1", assignment_id=assignment.id)

    use_case.execute(event)

    updated = repository.get_by_id(assignment.id)
    assert updated is not None
    assert updated.status == AssignmentStatus.INTERRUMPIDA_POR_INCIDENTE
    assert publisher.interrupted_employee_emails == [None]


def test_reassigns_a_substitute_vehicle_automatically_when_one_is_available() -> None:
    assignment = _en_curso_assignment()
    repository = FakeAssignmentRepository([assignment])
    publisher = FakeEventPublisher()
    vehicle_directory = FakeVehicleDirectory(active_ids=["veh-1", "veh-2"])
    use_case = _use_case(repository, publisher, vehicle_directory=vehicle_directory)
    event = SevereIncidentReportedEvent(incident_id="inc-1", assignment_id=assignment.id)

    use_case.execute(event)

    assert publisher.interrupted_reassignment_results == ["AUTOMATIC_SUCCESSFUL"]
    [new_assignment_id] = publisher.interrupted_new_assignment_ids
    assert new_assignment_id is not None

    new_assignment = repository.get_by_id(uuid.UUID(new_assignment_id))
    assert new_assignment is not None
    assert new_assignment.vehicle_id == "veh-2"
    assert new_assignment.driver_id == assignment.driver_id
    assert new_assignment.employee_id == assignment.employee_id
    assert new_assignment.start_date == assignment.start_date
    assert new_assignment.end_date == assignment.end_date
    assert new_assignment.status == AssignmentStatus.PENDIENTE
    assert publisher.published == [new_assignment]


def test_reassignment_fails_when_the_only_candidate_is_the_crashed_vehicle() -> None:
    assignment = _en_curso_assignment()
    repository = FakeAssignmentRepository([assignment])
    publisher = FakeEventPublisher()
    vehicle_directory = FakeVehicleDirectory(active_ids=["veh-1"])
    use_case = _use_case(repository, publisher, vehicle_directory=vehicle_directory)
    event = SevereIncidentReportedEvent(incident_id="inc-1", assignment_id=assignment.id)

    use_case.execute(event)

    assert publisher.interrupted_reassignment_results == ["AUTOMATIC_FAILED"]
    assert publisher.interrupted_new_assignment_ids == [None]
    assert publisher.published == []


def test_reassignment_fails_when_the_only_candidate_is_blocked() -> None:
    assignment = _en_curso_assignment()
    repository = FakeAssignmentRepository([assignment])
    publisher = FakeEventPublisher()
    vehicle_directory = FakeVehicleDirectory(active_ids=["veh-1", "veh-2"])
    vehicle_block_repository = FakeVehicleBlockRepository(blocked={"veh-2"})
    use_case = _use_case(
        repository,
        publisher,
        vehicle_directory=vehicle_directory,
        vehicle_block_repository=vehicle_block_repository,
    )
    event = SevereIncidentReportedEvent(incident_id="inc-1", assignment_id=assignment.id)

    use_case.execute(event)

    assert publisher.interrupted_reassignment_results == ["AUTOMATIC_FAILED"]


def test_reassignment_fails_when_the_only_candidate_is_already_busy() -> None:
    assignment = _en_curso_assignment()
    busy_vehicle_assignment = Assignment.request(
        employee_id="emp-2",
        vehicle_id="veh-2",
        driver_id="drv-2",
        vehicle_type="CAMIONETA",
        start_date=date(2026, 3, 5),
        end_date=date(2026, 3, 8),
    )
    repository = FakeAssignmentRepository([assignment, busy_vehicle_assignment])
    publisher = FakeEventPublisher()
    vehicle_directory = FakeVehicleDirectory(active_ids=["veh-1", "veh-2"])
    use_case = _use_case(repository, publisher, vehicle_directory=vehicle_directory)
    event = SevereIncidentReportedEvent(incident_id="inc-1", assignment_id=assignment.id)

    use_case.execute(event)

    assert publisher.interrupted_reassignment_results == ["AUTOMATIC_FAILED"]


def test_reassignment_fails_when_vehiculos_is_unavailable() -> None:
    assignment = _en_curso_assignment()
    repository = FakeAssignmentRepository([assignment])
    publisher = FakeEventPublisher()
    vehicle_directory = FakeVehicleDirectory(unavailable=True)
    use_case = _use_case(repository, publisher, vehicle_directory=vehicle_directory)
    event = SevereIncidentReportedEvent(incident_id="inc-1", assignment_id=assignment.id)

    use_case.execute(event)

    updated = repository.get_by_id(assignment.id)
    assert updated is not None
    assert updated.status == AssignmentStatus.INTERRUMPIDA_POR_INCIDENTE
    assert publisher.interrupted_reassignment_results == ["AUTOMATIC_FAILED"]
    assert publisher.interrupted_new_assignment_ids == [None]


def test_ignores_an_event_for_an_assignment_that_does_not_exist() -> None:
    repository = FakeAssignmentRepository([])
    publisher = FakeEventPublisher()
    use_case = _use_case(repository, publisher)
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
    use_case = _use_case(repository, publisher)
    event = SevereIncidentReportedEvent(incident_id="inc-1", assignment_id=assignment.id)

    use_case.execute(event)

    assert publisher.interrupted == []
    updated = repository.get_by_id(assignment.id)
    assert updated is not None
    assert updated.status == AssignmentStatus.PENDIENTE
