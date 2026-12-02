"""Caso de uso: reaccionar a vehicle_status_changed_event (Vehiculos, G7).

Si `is_assignable` es false, el vehiculo deja de ofrecerse en asignaciones
nuevas (CreateAssignmentUseCase filtra contra VehicleBlockRepository). Si
vuelve a true, se libera.

Nota: Vehiculos ya filtra por status=ACTIVE en GET /vehicles, y
CreateAssignmentUseCase consulta ese endpoint en vivo en cada solicitud, asi
que esto es una capa de seguridad adicional (defensa en profundidad) mas que
la unica proteccion contra ofrecer un vehiculo bloqueado.
"""

from __future__ import annotations

from dataclasses import dataclass

from assignments.application.ports.vehicle_block_repository import VehicleBlockRepository


@dataclass(frozen=True)
class VehicleStatusChangedEvent:
    """Datos minimos que `application/` necesita de vehicle_status_changed_event."""

    vehicle_id: str
    is_assignable: bool


class HandleVehicleStatusChangedEventUseCase:
    """Bloquea o libera un vehiculo para asignaciones nuevas."""

    def __init__(self, repository: VehicleBlockRepository) -> None:
        self._repository = repository

    def execute(self, event: VehicleStatusChangedEvent) -> None:
        if event.is_assignable:
            self._repository.unblock(event.vehicle_id)
        else:
            self._repository.block(event.vehicle_id)
