"""Pruebas de integracion de SqlAlchemyVehicleBlockRepository contra PostgreSQL real."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy.orm import Session, sessionmaker
from testcontainers.community.postgres import PostgresContainer

from assignments.adapters.outbound.persistence import (
    Base,
    SqlAlchemyVehicleBlockRepository,
)
from assignments.adapters.outbound.persistence.engine import build_engine, build_session_factory
from assignments.config import Settings

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def session_factory() -> Iterator[sessionmaker[Session]]:
    with PostgresContainer("postgres:16-alpine", driver="psycopg") as postgres:
        settings = Settings(database_url=postgres.get_connection_url())
        engine = build_engine(settings)
        Base.metadata.create_all(engine)
        yield build_session_factory(engine)


@pytest.fixture
def repository(session_factory: sessionmaker[Session]) -> SqlAlchemyVehicleBlockRepository:
    with session_factory() as session:
        session.query(Base.metadata.tables["blocked_vehicles"]).delete()
        session.commit()
    return SqlAlchemyVehicleBlockRepository(session_factory)


def test_block_adds_the_vehicle_to_blocked_ids(
    repository: SqlAlchemyVehicleBlockRepository,
) -> None:
    repository.block("veh-1")

    assert repository.blocked_ids() == {"veh-1"}


def test_blocking_an_already_blocked_vehicle_is_idempotent(
    repository: SqlAlchemyVehicleBlockRepository,
) -> None:
    repository.block("veh-1")
    repository.block("veh-1")

    assert repository.blocked_ids() == {"veh-1"}


def test_unblock_removes_the_vehicle_from_blocked_ids(
    repository: SqlAlchemyVehicleBlockRepository,
) -> None:
    repository.block("veh-1")

    repository.unblock("veh-1")

    assert repository.blocked_ids() == set()


def test_unblocking_a_vehicle_that_was_never_blocked_does_nothing(
    repository: SqlAlchemyVehicleBlockRepository,
) -> None:
    repository.unblock("veh-never-blocked")

    assert repository.blocked_ids() == set()
