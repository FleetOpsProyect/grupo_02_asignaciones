"""Cliente OAuth2 client_credentials contra el User Pool de Cognito.

El API Gateway que expone Vehiculos y Conductores exige un access token
Bearer emitido por Cognito. Este proveedor lo obtiene (flujo M2M, sin
usuario de por medio) y lo cachea hasta un margen antes de que venza, para
no pedir uno nuevo en cada llamada saliente.
"""

from __future__ import annotations

import time

import requests

from assignments.application.errors import ExternalServiceUnavailableError

_EXPIRY_SAFETY_MARGIN_SECONDS = 60


class CognitoM2MTokenProvider:
    """Obtiene y cachea un access token del endpoint /oauth2/token de Cognito."""

    def __init__(
        self,
        token_url: str,
        client_id: str,
        client_secret: str,
        scope: str | None,
        timeout_seconds: float,
    ) -> None:
        self._token_url = token_url
        self._client_id = client_id
        self._client_secret = client_secret
        self._scope = scope
        self._timeout_seconds = timeout_seconds
        self._cached_token: str | None = None
        self._expires_at: float = 0.0

    def get_token(self) -> str:
        if self._cached_token is not None and time.monotonic() < self._expires_at:
            return self._cached_token

        data = {"grant_type": "client_credentials"}
        if self._scope:
            data["scope"] = self._scope

        try:
            response = requests.post(
                self._token_url,
                data=data,
                auth=(self._client_id, self._client_secret),
                timeout=self._timeout_seconds,
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as error:
            raise ExternalServiceUnavailableError(
                f"{self._token_url} no respondio al pedir un token"
            ) from error

        token = payload.get("access_token") if isinstance(payload, dict) else None
        if not isinstance(token, str):
            raise ExternalServiceUnavailableError(
                f"Respuesta inesperada de {self._token_url}: falta access_token"
            )

        expires_in = payload.get("expires_in", 0)
        if not isinstance(expires_in, int | float):
            expires_in = 0

        self._cached_token = token
        self._expires_at = time.monotonic() + max(expires_in - _EXPIRY_SAFETY_MARGIN_SECONDS, 0)
        return token
