"""Helper interno compartido por los clientes HTTP a Vehiculos y Conductores.

Ambos microservicios (Vehiculos G7 y Conductores G9) envuelven el listado de
resultados dentro de la clave `"content"` de un objeto JSON:
- Conductores: `{"content": [{"id": "..."}], "total": ..., "truncated": ...}`
- Vehiculos: `{"content": [{"id" | "vehicle_id": "..."}], "page": ..., "size": ...,
  "total": ..., "summary": ...}`
"""

from __future__ import annotations

from typing import Protocol

import requests

from assignments.application.errors import ExternalServiceUnavailableError


class TokenProvider(Protocol):
    """Fuente de un access token Bearer para autenticar llamadas salientes."""

    def get_token(self) -> str: ...


def fetch_json_list(
    url: str,
    params: dict[str, str],
    timeout_seconds: float,
    token_provider: TokenProvider | None = None,
    extra_headers: dict[str, str] | None = None,
) -> list[dict[str, object]]:
    """Hace un GET y extrae la lista de objetos desde la clave `"content"`.

    Si se pasa `token_provider`, el token que entrega se manda como header
    `Authorization: Bearer <token>` (requerido por el authorizer de Cognito
    que protege el API Gateway). `extra_headers` se agrega tal cual (por
    ejemplo `X-Api-Key`, para servicios que exigen llave propia en vez de, o
    ademas de, el Bearer token). Traduce cualquier falla de red, timeout,
    respuesta no-2xx o formato JSON inesperado a ExternalServiceUnavailableError,
    que la capa de aplicacion mapea a 503; lo mismo pasa si falla la obtencion
    del propio token.
    """
    headers: dict[str, str] = {}
    if token_provider is not None:
        headers["Authorization"] = f"Bearer {token_provider.get_token()}"
    if extra_headers:
        headers.update(extra_headers)

    try:
        response = requests.get(url, params=params, headers=headers, timeout=timeout_seconds)
        response.raise_for_status()
    except requests.RequestException as error:
        raise ExternalServiceUnavailableError(f"{url} no respondio") from error

    try:
        payload = response.json()
    except ValueError as error:
        raise ExternalServiceUnavailableError(
            f"Respuesta inesperada de {url}: JSON invalido"
        ) from error

    if isinstance(payload, dict) and isinstance(payload.get("content"), list):
        items = payload["content"]
    elif isinstance(payload, list):
        items = payload
    else:
        raise ExternalServiceUnavailableError(
            f"Respuesta inesperada de {url}: se esperaba un objeto con lista 'content'"
        )

    if not all(isinstance(item, dict) for item in items):
        raise ExternalServiceUnavailableError(
            f"Respuesta inesperada de {url}: elementos de 'content' no son objetos"
        )

    return [dict(item) for item in items]


def fetch_json_object(
    url: str,
    timeout_seconds: float,
    token_provider: TokenProvider | None = None,
    extra_headers: dict[str, str] | None = None,
) -> dict[str, object] | None:
    """Hace un GET a un recurso puntual (ej. GET /drivers/{id}) y devuelve su JSON.

    Un 404 se trata como "no existe" y devuelve None, no un error: a diferencia
    de `fetch_json_list`, aqui faltar el recurso es un resultado normal, no una
    falla del servicio. Cualquier otro problema (red, timeout, 5xx, JSON
    invalido) sigue traduciendose a ExternalServiceUnavailableError.
    """
    headers: dict[str, str] = {}
    if token_provider is not None:
        headers["Authorization"] = f"Bearer {token_provider.get_token()}"
    if extra_headers:
        headers.update(extra_headers)

    try:
        response = requests.get(url, headers=headers, timeout=timeout_seconds)
        if response.status_code == 404:
            return None
        response.raise_for_status()
    except requests.RequestException as error:
        raise ExternalServiceUnavailableError(f"{url} no respondio") from error

    try:
        payload = response.json()
    except ValueError as error:
        raise ExternalServiceUnavailableError(
            f"Respuesta inesperada de {url}: JSON invalido"
        ) from error

    if not isinstance(payload, dict):
        raise ExternalServiceUnavailableError(
            f"Respuesta inesperada de {url}: se esperaba un objeto JSON"
        )

    return payload


def extract_ids(payload: list[dict[str, object]]) -> list[str]:
    """Extrae el identificador (`id` o `vehicle_id`) de cada objeto de la respuesta."""
    ids: list[str] = []
    for item in payload:
        raw_id = item.get("id") if item.get("id") is not None else item.get("vehicle_id")
        if raw_id is not None:
            ids.append(str(raw_id))
    return ids


class UnconfiguredDirectory:
    """Placeholder cuando la URL del servicio externo no esta configurada.

    Cualquier llamada falla con ExternalServiceUnavailableError (503), igual
    que si el servicio real estuviera caido. `main.py` lo usa en vez de
    HttpVehicleDirectory/HttpDriverDirectory mientras no se conecte un
    ambiente real de Vehiculos/Conductores.
    """

    def __init__(self, service_name: str) -> None:
        self._service_name = service_name

    def find_active(self, *args: object, **kwargs: object) -> list[str]:
        raise ExternalServiceUnavailableError(
            f"{self._service_name} no esta configurado (falta su URL)"
        )

    def find_email(self, *args: object, **kwargs: object) -> str | None:
        raise ExternalServiceUnavailableError(
            f"{self._service_name} no esta configurado (falta su URL)"
        )
