"""Caso de uso: reaccionar a severe_incident_reported_event (Incidentes, G5).

Interrumpe la asignacion afectada e intenta reasignar automaticamente el
vehiculo (nunca el conductor, que sigue siendo el mismo, y con las mismas
fechas de la asignacion original). Publica interrupted_assignment_event en
TODOS los casos, como exige el catalogo ("debe publicarse en TODOS los casos,
incluida la reasignacion automatica exitosa; si no, Telemetria nunca cierra
la ruta"), reflejando en `reassignment_result` si el intento de reasignacion
tuvo exito (AUTOMATIC_SUCCESSFUL, con new_assignment_id) o no (AUTOMATIC_FAILED).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from assignments.application.errors import ExternalServiceUnavailableError
from assignments.application.ports.assignment_repository import AssignmentRepository
from assignments.application.ports.event_publisher import AssignmentEventPublisher
from assignments.application.ports.fleet_directory import DriverDirectoryPort, VehicleDirectoryPort
from assignments.application.ports.vehicle_block_repository import VehicleBlockRepository
from assignments.domain.assignment import Assignment
from assignments.domain.exceptions import InvalidTransitionError

logger = logging.getLogger(__name__)

_AUTOMATIC_SUCCESSFUL = "AUTOMATIC_SUCCESSFUL"
_AUTOMATIC_FAILED = "AUTOMATIC_FAILED"


@dataclass(frozen=True)
class SevereIncidentReportedEvent:
    """Datos minimos que `application/` necesita de severe_incident_reported_event."""

    incident_id: str
    assignment_id: uuid.UUID
    correlation_id: str | None = None


class HandleSevereIncidentEventUseCase:
    """Interrumpe la asignacion e intenta reasignar automaticamente el vehiculo."""

    def __init__(
        self,
        repository: AssignmentRepository,
        event_publisher: AssignmentEventPublisher,
        driver_directory: DriverDirectoryPort,
        vehicle_directory: VehicleDirectoryPort,
        vehicle_block_repository: VehicleBlockRepository,
    ) -> None:
        self._repository = repository
        self._event_publisher = event_publisher
        self._driver_directory = driver_directory
        self._vehicle_directory = vehicle_directory
        self._vehicle_block_repository = vehicle_block_repository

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

        reassignment_result, new_assignment_id = self._attempt_vehicle_reassignment(assignment)

        outbox_event = self._event_publisher.interrupted_assignment(
            assignment,
            incident_id=event.incident_id,
            reassignment_result=reassignment_result,
            new_assignment_id=new_assignment_id,
            correlation_id=event.correlation_id,
            employee_email=self._find_driver_email(assignment.driver_id),
        )
        self._repository.update(assignment, outbox_event)

    def _attempt_vehicle_reassignment(self, assignment: Assignment) -> tuple[str, str | None]:
        """Busca un vehiculo sustituto activo del mismo tipo, libre para las
        mismas fechas, y crea una asignacion nueva con el mismo conductor,
        empleado y fechas. El vehiculo siniestrado nunca es candidato (ya
        deberia estar bloqueado via vehicle_status_changed_event, pero se
        excluye tambien de forma explicita por seguridad).
        """
        try:
            candidate_ids = self._vehicle_directory.find_active(
                assignment.vehicle_type, assignment.end_date
            )
        except ExternalServiceUnavailableError:
            logger.warning(
                "severe_incident_reported_event: Vehiculos no respondio buscando "
                "sustituto para la asignacion %s, se publica AUTOMATIC_FAILED",
                assignment.id,
            )
            return _AUTOMATIC_FAILED, None

        blocked_ids = self._vehicle_block_repository.blocked_ids()
        busy_ids = self._repository.busy_vehicle_ids(
            candidate_ids, assignment.start_date, assignment.end_date
        )
        substitute_vehicle_id = next(
            (
                vehicle_id
                for vehicle_id in candidate_ids
                if vehicle_id != assignment.vehicle_id
                and vehicle_id not in blocked_ids
                and vehicle_id not in busy_ids
            ),
            None,
        )
        if substitute_vehicle_id is None:
            return _AUTOMATIC_FAILED, None

        new_assignment = Assignment.request(
            employee_id=assignment.employee_id,
            vehicle_id=substitute_vehicle_id,
            driver_id=assignment.driver_id,
            vehicle_type=assignment.vehicle_type,
            start_date=assignment.start_date,
            end_date=assignment.end_date,
        )
        new_assignment.origin = assignment.origin
        new_assignment.destination = assignment.destination
        created_event = self._event_publisher.assignment_created(new_assignment)
        self._repository.add(new_assignment, created_event)
        return _AUTOMATIC_SUCCESSFUL, str(new_assignment.id)

    def _find_driver_email(self, driver_id: str) -> str | None:
        """Mejor esfuerzo: no hay directorio de empleados, se usa el email del
        conductor via Conductores. Si Conductores no responde o no tiene el
        dato, no debe bloquear la interrupcion de la asignacion: se registra
        y se publica el evento con employee_email=None.
        """
        try:
            return self._driver_directory.find_email(driver_id)
        except ExternalServiceUnavailableError:
            logger.warning(
                "severe_incident_reported_event: no se pudo obtener el email del "
                "conductor %s via Conductores, se publica employee_email=null",
                driver_id,
            )
            return None
