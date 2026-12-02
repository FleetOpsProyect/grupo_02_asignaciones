"""Puerto: registro de vehiculos bloqueados (is_assignable=false).

Se alimenta de vehicle_status_changed_event (Vehiculos, G7) y lo consulta
CreateAssignmentUseCase antes de ofrecer un vehiculo para una asignacion
nueva. Nota: Vehiculos ya filtra por status=ACTIVE en GET /vehicles, asi que
esto es una capa de seguridad adicional (defensa en profundidad), no la unica
proteccion contra ofrecer un vehiculo bloqueado.
"""

from __future__ import annotations

from typing import Protocol


class VehicleBlockRepository(Protocol):
    """Puerto de persistencia de vehiculos no asignables."""

    def block(self, vehicle_id: str) -> None:
        """Marca un vehiculo como no asignable."""
        ...

    def unblock(self, vehicle_id: str) -> None:
        """Quita la marca de no asignable de un vehiculo."""
        ...

    def blocked_ids(self) -> set[str]:
        """Ids de todos los vehiculos actualmente marcados como no asignables."""
        ...
