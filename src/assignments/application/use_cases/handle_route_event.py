"""Caso de uso: reaccionar a route_started_event y route_completed_event
(Telemetria y Rutas, G6). Ambos llegan por la misma cola/topico.

route_completed_event trae `route_status` en COMPLETED o INTERRUPTED; los dos
casos cierran la asignacion con `finish()` (igual que documenta el dominio:
"Transicion disparada por RutaFinalizadaEvent"). INTERRUMPIDA_POR_INCIDENTE
queda reservado para severe_incident_reported_event, no para una ruta
interrumpida por otra causa.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from assignments.application.ports.assignment_repository import AssignmentRepository
from assignments.domain.exceptions import InvalidTransitionError

logger = logging.getLogger(__name__)

ROUTE_STARTED_EVENT = "route_started_event"
ROUTE_COMPLETED_EVENT = "route_completed_event"


@dataclass(frozen=True)
class RouteEvent:
    """Datos minimos que `application/` necesita de un evento de rutas."""

    event_type: str
    assignment_id: uuid.UUID
    route_status: str | None = None


class HandleRouteEventUseCase:
    """Avanza la asignacion segun el evento de ruta recibido."""

    def __init__(self, repository: AssignmentRepository) -> None:
        self._repository = repository

    def execute(self, event: RouteEvent) -> None:
        assignment = self._repository.get_by_id(event.assignment_id)
        if assignment is None:
            logger.warning(
                "%s: no existe la asignacion %s, se ignora", event.event_type, event.assignment_id
            )
            return

        try:
            if event.event_type == ROUTE_STARTED_EVENT:
                assignment.start()
            else:
                assignment.finish()
        except InvalidTransitionError:
            # Entrega al menos una vez, u otro evento ya la movio antes: la
            # maquina de estados ya protege contra aplicarlo dos veces.
            logger.info(
                "%s: la asignacion %s ya no admite esa transicion (status=%s), se ignora",
                event.event_type,
                assignment.id,
                assignment.status,
            )
            return

        self._repository.update(assignment)
