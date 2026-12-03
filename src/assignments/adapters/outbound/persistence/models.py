"""Modelos SQLAlchemy de las tablas `assignments` y `outbox_events`."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Date, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from assignments.adapters.outbound.persistence.base import Base


class AssignmentModel(Base):
    """Fila de `assignments`. Ningun registro se elimina, solo cambia `status`."""

    __tablename__ = "assignments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    employee_id: Mapped[str] = mapped_column(String(64), index=True)
    vehicle_id: Mapped[str] = mapped_column(String(64), index=True)
    driver_id: Mapped[str] = mapped_column(String(64), index=True)
    vehicle_type: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), index=True)
    start_date: Mapped[date] = mapped_column(Date, index=True)
    end_date: Mapped[date] = mapped_column(Date, index=True)
    origin: Mapped[str | None] = mapped_column(String(255))
    destination: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class OutboxEventModel(Base):
    """Fila de `outbox_events`: un evento de asignaciones pendiente o ya publicado a SNS.

    `payload` ya es el sobre completo (event_id, event_type, occurred_at,
    source, correlation_id, data) tal como se publica, para que el
    publicador de fondo no tenga que rearmarlo.
    """

    __tablename__ = "outbox_events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    event_type: Mapped[str] = mapped_column(String(128), index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    published: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BlockedVehicleModel(Base):
    """Fila de `blocked_vehicles`: vehiculos que Vehiculos marco no asignables
    (is_assignable=false en vehicle_status_changed_event).

    Su sola presencia aqui es la marca de bloqueo; se borra al volver a ser
    asignable (no se guarda historial de bloqueos).
    """

    __tablename__ = "blocked_vehicles"

    vehicle_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    blocked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
