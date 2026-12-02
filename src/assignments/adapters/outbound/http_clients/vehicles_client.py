"""Cliente HTTP al servicio de Vehiculos (otro microservicio de FleetOps).

Implementa VehicleDirectoryPort. Puede llamar via API Gateway (con token
Cognito) o directo a Vehiculos por IP:puerto (VEHICLES_BASE_URL), que exige
en su lugar un header `X-Api-Key` propio (VEHICLES_API_KEY) en vez de un
Bearer token: asi lo definio el equipo de Vehiculos para las llamadas entre
microservicios, dejando el Gateway solo para el cliente externo.
"""

from __future__ import annotations

from datetime import date

from assignments.adapters.outbound.http_clients._shared import (
    TokenProvider,
    extract_ids,
    fetch_json_list,
)

_PAGE_SIZE = 100


class HttpVehicleDirectory:
    """Consulta GET /vehicles?status=ACTIVE&type={tipo}&valid_until={fecha}, paginado."""

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float,
        token_provider: TokenProvider | None = None,
        api_key: str | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._token_provider = token_provider
        self._api_key = api_key

    def find_active(self, vehicle_type: str, valid_until: date) -> list[str]:
        ids: list[str] = []
        page = 0
        extra_headers = {"X-Api-Key": self._api_key} if self._api_key else None
        while True:
            payload = fetch_json_list(
                f"{self._base_url}/vehicles",
                params={
                    "status": "ACTIVE",
                    "type": vehicle_type,
                    "valid_until": valid_until.isoformat(),
                    "size": str(_PAGE_SIZE),
                    "page": str(page),
                },
                timeout_seconds=self._timeout_seconds,
                token_provider=self._token_provider,
                extra_headers=extra_headers,
            )
            ids.extend(extract_ids(payload))
            if len(payload) < _PAGE_SIZE:
                return ids
            page += 1


class StubVehicleDirectory:
    """Directorio en memoria temporal con IDs de ejemplo para Vehiculos.

    Se usa mientras /vehicles no este disponible en el API Gateway, para
    probar POST /assignment en produccion junto con Conductores real.
    """

    def __init__(self, ids: tuple[str, ...] = ("veh-1", "veh-2", "veh-3")) -> None:
        self._ids = ids

    def find_active(self, vehicle_type: str, valid_until: date) -> list[str]:
        return list(self._ids)
