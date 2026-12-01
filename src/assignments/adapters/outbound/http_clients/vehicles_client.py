"""Cliente HTTP al servicio de Vehiculos (otro microservicio de FleetOps).

Implementa VehicleDirectoryPort. Ver `_shared.py` para la nota sobre el
contrato real de la respuesta, que todavia no esta acordado entre los equipos.
"""

from __future__ import annotations

from datetime import date

from assignments.adapters.outbound.http_clients._shared import (
    TokenProvider,
    extract_ids,
    fetch_json_list,
)


class HttpVehicleDirectory:
    """Consulta GET /vehiculos?estado=ACTIVO&tipo={tipo}&vigencia_hasta={fecha}."""

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float,
        token_provider: TokenProvider | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._token_provider = token_provider

    def find_active(self, vehicle_type: str, valid_until: date) -> list[str]:
        payload = fetch_json_list(
            f"{self._base_url}/vehicles",
            params={
                "status": "ACTIVE",
                "type": vehicle_type,
                "valid_until": valid_until.isoformat(),
            },
            timeout_seconds=self._timeout_seconds,
            token_provider=self._token_provider,
        )
        return extract_ids(payload)


class StubVehicleDirectory:
    """Directorio en memoria temporal con IDs de ejemplo para Vehiculos.

    Se usa mientras /vehicles no este disponible en el API Gateway, para
    probar POST /assignment en produccion junto con Conductores real.
    """

    def __init__(self, ids: tuple[str, ...] = ("veh-1", "veh-2", "veh-3")) -> None:
        self._ids = ids

    def find_active(self, vehicle_type: str, valid_until: date) -> list[str]:
        return list(self._ids)
