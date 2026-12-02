"""Pruebas de integracion de SqlAlchemyAssignmentRepository contra PostgreSQL real."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import date

import pytest
from sqlalchemy.orm import Session, sessionmaker
from testcontainers.community.postgres import PostgresContainer

from assignments.adapters.outbound.persistence import (
    Base,
    OutboxEventModel,
    SqlAlchemyAssignmentRepository,
)
from assignments.adapters.outbound.persistence.engine import build_engine, build_session_factory
from assignments.application.ports.assignment_repository import AssignmentFilters
from assignments.application.ports.event_publisher import OutboxEvent
from assignments.config import Settings
from assignments.domain.assignment import Assignment, AssignmentStatus
from assignments.domain.exceptions import AssignmentNotFoundError

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def session_factory() -> Iterator[sessionmaker[Session]]:
    with PostgresContainer("postgres:16-alpine", driver="psycopg") as postgres:
        settings = Settings(database_url=postgres.get_connection_url())
        engine = build_engine(settings)
        Base.metadata.create_all(engine)
        yield build_session_factory(engine)


@pytest.fixture
def repository(
    session_factory: sessionmaker[Session],
) -> SqlAlchemyAssignmentRepository:
    with session_factory() as session:
        session.query(Base.metadata.tables["assignments"]).delete()
        session.query(Base.metadata.tables["outbox_events"]).delete()
        session.commit()
    return SqlAlchemyAssignmentRepository(session_factory)


def _outbox_event(assignment: Assignment) -> OutboxEvent:
    return OutboxEvent(
        id=uuid.uuid4(),
        event_type="assignment_created_event",
        payload={"data": {"assignment_id": str(assignment.id)}},
    )


def _add(repository: SqlAlchemyAssignmentRepository, assignment: Assignment) -> Assignment:
    repository.add(assignment, _outbox_event(assignment))
    return assignment


def _assignment(
    employee_id: str = "emp-1",
    vehicle_id: str = "veh-1",
    driver_id: str = "drv-1",
    status: AssignmentStatus = AssignmentStatus.PENDIENTE,
    start: date = date(2026, 3, 1),
    end: date = date(2026, 3, 5),
) -> Assignment:
    assignment = Assignment.request(
        employee_id=employee_id,
        vehicle_id=vehicle_id,
        driver_id=driver_id,
        vehicle_type="CAMIONETA",
        start_date=start,
        end_date=end,
    )
    assignment.status = status
    return assignment


def test_add_and_get_by_id_round_trip(
    repository: SqlAlchemyAssignmentRepository, session_factory: sessionmaker[Session]
) -> None:
    assignment = _assignment()

    outbox_event = _outbox_event(assignment)
    repository.add(assignment, outbox_event)
    found = repository.get_by_id(assignment.id)

    assert found is not None
    assert found.id == assignment.id
    assert found.employee_id == assignment.employee_id
    assert found.status == AssignmentStatus.PENDIENTE
    assert found.origin is None

    with session_factory() as session:
        outbox_row = session.get(OutboxEventModel, outbox_event.id)
    assert outbox_row is not None
    assert outbox_row.event_type == "assignment_created_event"
    assert outbox_row.published is False


def test_get_by_id_returns_none_when_missing(repository: SqlAlchemyAssignmentRepository) -> None:
    assert repository.get_by_id(_assignment().id) is None


def test_update_raises_when_the_assignment_does_not_exist(
    repository: SqlAlchemyAssignmentRepository,
) -> None:
    with pytest.raises(AssignmentNotFoundError):
        repository.update(_assignment())


def test_search_filters_by_employee_and_paginates(
    repository: SqlAlchemyAssignmentRepository,
) -> None:
    for i in range(3):
        _add(repository, _assignment(employee_id="emp-1", vehicle_id=f"veh-{i}"))
    _add(repository, _assignment(employee_id="emp-2"))

    items, total = repository.search(AssignmentFilters(employee_id="emp-1"), page=1, size=2)

    assert total == 3
    assert len(items) == 2
    assert all(item.employee_id == "emp-1" for item in items)


def test_count_by_status_ignores_the_status_filter(
    repository: SqlAlchemyAssignmentRepository,
) -> None:
    _add(repository, _assignment(status=AssignmentStatus.PENDIENTE))
    _add(repository, _assignment(status=AssignmentStatus.EN_CURSO))
    _add(repository, _assignment(status=AssignmentStatus.FINALIZADA))

    summary = repository.count_by_status(
        AssignmentFilters(statuses=frozenset({AssignmentStatus.PENDIENTE}))
    )

    assert summary[AssignmentStatus.PENDIENTE] == 1
    assert summary[AssignmentStatus.EN_CURSO] == 1
    assert summary[AssignmentStatus.FINALIZADA] == 1
    assert summary[AssignmentStatus.INTERRUMPIDA_POR_INCIDENTE] == 0


def test_update_persists_a_status_change_and_its_outbox_event(
    repository: SqlAlchemyAssignmentRepository, session_factory: sessionmaker[Session]
) -> None:
    assignment = _add(repository, _assignment())
    assignment.status = AssignmentStatus.EN_CURSO

    interrupted_event = OutboxEvent(
        id=uuid.uuid4(),
        event_type="interrupted_assignment_event",
        payload={"data": {"assignment_id": str(assignment.id)}},
    )
    repository.update(assignment, interrupted_event)

    found = repository.get_by_id(assignment.id)
    assert found is not None
    assert found.status == AssignmentStatus.EN_CURSO

    with session_factory() as session:
        outbox_row = session.get(OutboxEventModel, interrupted_event.id)
    assert outbox_row is not None
    assert outbox_row.event_type == "interrupted_assignment_event"


def test_update_without_an_outbox_event_only_changes_the_assignment(
    repository: SqlAlchemyAssignmentRepository,
) -> None:
    assignment = _add(repository, _assignment())
    assignment.status = AssignmentStatus.FINALIZADA

    repository.update(assignment)

    found = repository.get_by_id(assignment.id)
    assert found is not None
    assert found.status == AssignmentStatus.FINALIZADA


def test_busy_vehicle_ids_only_counts_overlapping_active_assignments(
    repository: SqlAlchemyAssignmentRepository,
) -> None:
    _add(
        repository,
        _assignment(vehicle_id="veh-busy", start=date(2026, 3, 3), end=date(2026, 3, 10)),
    )
    _add(
        repository,
        _assignment(
            vehicle_id="veh-finished",
            status=AssignmentStatus.FINALIZADA,
            start=date(2026, 3, 3),
            end=date(2026, 3, 10),
        ),
    )
    _add(
        repository, _assignment(vehicle_id="veh-free", start=date(2026, 4, 1), end=date(2026, 4, 5))
    )

    busy = repository.busy_vehicle_ids(
        ["veh-busy", "veh-finished", "veh-free"], date(2026, 3, 1), date(2026, 3, 5)
    )

    assert busy == {"veh-busy"}
