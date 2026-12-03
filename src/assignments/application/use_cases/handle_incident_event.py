"""Caso de uso: reaccionar a severe_incident_reported_event (Incidentes, G5).

Interrumpe la asignacion afectada y publica interrupted_assignment_event,
como exige el catalogo ("debe publicarse en TODOS los casos, incluida la
reasignacion automatica exitosa; si no, Telemetria nunca cierra la ruta").
Hoy no se intenta reasignacion automatica: `reassignment_result` siempre es
MANUAL_REQUIRED. La reasignacion automatica queda pendiente de diseno con el
equipo (fue explicitamente pospuesta: depende de reglas de negocio que
todavia no se han definido).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from assignments.application.ports.assignment_repository import AssignmentRepository
from assignments.application.ports.event_publisher import AssignmentEventPublisher
from assignments.domain.exceptions import InvalidTransitionError

logger = logging.getLogger(__name__)

_MANUAL_REQUIRED = "MANUAL_REQUIRED"


@dataclass(frozen=True)
class SevereIncidentReportedEvent:
    """Datos minimos que `application/` necesita de severe_incident_reported_event."""

    incident_id: str
    assignment_id: uuid.UUID
    correlation_id: str | None = None


class HandleSevereIncidentEventUseCase:
    """Pasa la asignacion a INTERRUMPIDA_POR_INCIDENTE y publica el evento resultante."""

    def __init__(
        self,
        repository: AssignmentRepository,
        event_publisher: AssignmentEventPublisher,
    ) -> None:
        self._repository = repository
        self._event_publisher = event_publisher

    def execute(self, event: SevereIncidentReportedEvent) -> None:
        assignment = self._repository.get_by_id(event.assignment_id)
        if assignment is None:
            logger.warning(
                "severe_incident_reported_event: no existe la asignacion %s, se ignora",
                event.assignment_id,
            )
            return

        try:
            assignment.interrupt()
        except InvalidTransitionError:
            # Entrega al menos una vez (SQS) o el incidente ya se proceso antes:
            # la maquina de estados ya protege contra aplicarlo dos veces.
            logger.info(
                "severe_incident_reported_event: la asignacion %s ya no esta EN_CURSO "
                "(status=%s), se ignora",
                assignment.id,
                assignment.status,
            )
            return

        outbox_event = self._event_publisher.interrupted_assignment(
            assignment,
            incident_id=event.incident_id,
            reassignment_result=_MANUAL_REQUIRED,
            correlation_id=event.correlation_id,
        )
        self._repository.update(assignment, outbox_event)
