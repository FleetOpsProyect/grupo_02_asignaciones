"""Adapter de persistencia: implementa VehicleBlockRepository sobre PostgreSQL."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from assignments.adapters.outbound.persistence.models import BlockedVehicleModel


class SqlAlchemyVehicleBlockRepository:
    """Implementacion del puerto `VehicleBlockRepository` sobre PostgreSQL."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def block(self, vehicle_id: str) -> None:
        with self._session_factory() as session:
            if session.get(BlockedVehicleModel, vehicle_id) is None:
                session.add(
                    BlockedVehicleModel(vehicle_id=vehicle_id, blocked_at=datetime.now(UTC))
                )
                session.commit()

    def unblock(self, vehicle_id: str) -> None:
        with self._session_factory() as session:
            model = session.get(BlockedVehicleModel, vehicle_id)
            if model is not None:
                session.delete(model)
                session.commit()

    def blocked_ids(self) -> set[str]:
        with self._session_factory() as session:
            return set(session.scalars(select(BlockedVehicleModel.vehicle_id)).all())
