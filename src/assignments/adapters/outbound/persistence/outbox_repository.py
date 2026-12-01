"""Adapter de persistencia: lee y marca como publicados los eventos del outbox."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from assignments.adapters.outbound.persistence.models import OutboxEventModel


@dataclass(frozen=True)
class PendingOutboxEvent:
    """Fila pendiente de publicar, tal como la necesita el publicador de SNS."""

    id: uuid.UUID
    event_type: str
    payload: dict[str, Any]


class SqlAlchemyOutboxRepository:
    """Implementacion sobre PostgreSQL de lo que necesita `SnsOutboxPublisher`."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def fetch_pending(self, limit: int) -> list[PendingOutboxEvent]:
        with self._session_factory() as session:
            stmt = (
                select(OutboxEventModel)
                .where(OutboxEventModel.published.is_(False))
                .order_by(OutboxEventModel.created_at)
                .limit(limit)
            )
            models = session.scalars(stmt).all()
            return [
                PendingOutboxEvent(id=model.id, event_type=model.event_type, payload=model.payload)
                for model in models
            ]

    def mark_published(self, event_ids: list[uuid.UUID]) -> None:
        if not event_ids:
            return
        with self._session_factory() as session:
            stmt = select(OutboxEventModel).where(OutboxEventModel.id.in_(event_ids))
            now = datetime.now(UTC)
            for model in session.scalars(stmt).all():
                model.published = True
                model.published_at = now
            session.commit()
