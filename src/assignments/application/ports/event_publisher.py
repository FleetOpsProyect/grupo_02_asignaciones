"""Puerto para armar los eventos de dominio de Asignaciones.

El broker ya esta decidido (SNS/SQS, ver hoja FleetOps_Endpoints_y_Eventos).
Este puerto ya no publica nada directo: solo arma el evento (`OutboxEvent`)
listo para guardarse en `outbox_events` en la misma transaccion que el cambio
de dominio (Transactional Outbox, el mismo patron que usan los demas equipos).
La publicacion real a SNS la hace un proceso de fondo aparte que lee esa
tabla (`adapters/outbound/messaging/sns_outbox_publisher.py`).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Protocol

from assignments.domain.assignment import Assignment


@dataclass(frozen=True)
class OutboxEvent:
    """Evento de dominio listo para guardarse en `outbox_events`.

    `payload` ya es el sobre completo que se va a publicar tal cual
    (event_id, event_type, occurred_at, source, correlation_id, data), para
    que el publicador de fondo no tenga que conocer nada del dominio.
    """

    id: uuid.UUID
    event_type: str
    payload: dict[str, Any]


class AssignmentEventPublisher(Protocol):
    """Puerto que arma los eventos de asignaciones para el outbox."""

    def assignment_created(self, assignment: Assignment) -> OutboxEvent:
        """Arma `assignment_created_event` para guardarlo junto con la asignacion."""
        ...

    def interrupted_assignment(
        self,
        assignment: Assignment,
        *,
        incident_id: str,
        reassignment_result: str,
        new_assignment_id: str | None = None,
        correlation_id: str | None = None,
        employee_email: str | None = None,
    ) -> OutboxEvent:
        """Arma `interrupted_assignment_event` para guardarlo junto con el cambio de estado.

        `reassignment_result` es AUTOMATIC_SUCCESSFUL (con `new_assignment_id`)
        si se encontro vehiculo sustituto, o AUTOMATIC_FAILED si no (ver
        HandleSevereIncidentEventUseCase: solo se reasigna el vehiculo, nunca
        el conductor, y con las mismas fechas de la asignacion original).
        `employee_email` es el mejor dato disponible (email del conductor via
        Conductores, no hay directorio de empleados): None si no se pudo
        obtener.
        """
        ...
