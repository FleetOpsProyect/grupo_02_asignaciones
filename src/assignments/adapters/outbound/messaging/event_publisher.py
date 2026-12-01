"""Arma los eventos de asignaciones para el outbox (topic fleetops_assignment_events).

No publica nada directo: solo arma el sobre estandar del catalogo de eventos
de FleetOps. La publicacion real a SNS la hace el proceso de fondo
`SnsOutboxPublisher`, leyendo lo que este adapter deja en `outbox_events`.
"""

from __future__ import annotations

import uuid
from datetime import timedelta, timezone

from assignments.application.ports.event_publisher import OutboxEvent
from assignments.correlation import generate_correlation_id, get_correlation_id
from assignments.domain.assignment import Assignment

# Convencion del equipo: fechas y horas de los eventos en GMT-5 (Colombia).
_COLOMBIA_TZ = timezone(timedelta(hours=-5))
_SOURCE = "assignment"


class AssignmentEventFactory:
    """Implementacion de AssignmentEventPublisher: arma el evento, no lo publica."""

    def assignment_created(self, assignment: Assignment) -> OutboxEvent:
        event_id = uuid.uuid4()
        event_type = "assignment_created_event"
        payload = {
            "event_id": str(event_id),
            "event_type": event_type,
            "occurred_at": assignment.created_at.astimezone(_COLOMBIA_TZ).isoformat(),
            "source": _SOURCE,
            "correlation_id": get_correlation_id() or generate_correlation_id(),
            "data": {
                "assignment_id": str(assignment.id),
                "vehicle_id": assignment.vehicle_id,
                "driver_id": assignment.driver_id,
                "requester": assignment.employee_id,
                # "reason" lo pide el catalogo de eventos pero hoy ninguna HU
                # de creacion lo captura en el dominio: pendiente con el
                # equipo agregarlo o confirmar que se puede omitir por ahora.
                "expected_start_date": assignment.start_date.isoformat(),
                "expected_end_date": assignment.end_date.isoformat(),
                "origin": assignment.origin,
                "destination": assignment.destination,
            },
        }
        return OutboxEvent(id=event_id, event_type=event_type, payload=payload)
