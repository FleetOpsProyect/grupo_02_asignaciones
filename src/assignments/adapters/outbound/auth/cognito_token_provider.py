"""Cliente contra Cognito para autenticar las llamadas al API Gateway.

El API Gateway de FleetOps no usa un flujo M2M real (client_credentials):
el autorizador Lambda valida el rol (`cognito:groups`) que trae el ID token
contra un catalogo de rutas permitidas (por ejemplo, "GET /drivers" solo lo
puede invocar FLEET_ADMIN). Por eso este proveedor se autentica con
USER_PASSWORD_AUTH usando las credenciales de un usuario de prueba del rol
que el catalogo autorice, y usa el ID token (no el access token) como
Bearer, porque es el que trae ese rol.
"""

from __future__ import annotations

import time
from typing import Any

import requests

from assignments.application.errors import ExternalServiceUnavailableError

_EXPIRY_SAFETY_MARGIN_SECONDS = 60
_INITIATE_AUTH_TARGET = "AWSCognitoIdentityProviderService.InitiateAuth"


class CognitoM2MTokenProvider:
    """Obtiene y cachea un ID token de Cognito (USER_PASSWORD_AUTH)."""

    def __init__(
        self,
        idp_url: str,
        client_id: str,
        username: str,
        password: str,
        timeout_seconds: float,
    ) -> None:
        self._idp_url = idp_url
        self._client_id = client_id
        self._username = username
        self._password = password
        self._timeout_seconds = timeout_seconds
        self._cached_token: str | None = None
        self._expires_at: float = 0.0

    def get_token(self) -> str:
        if self._cached_token is not None and time.monotonic() < self._expires_at:
            return self._cached_token

        body: dict[str, Any] = {
            "AuthFlow": "USER_PASSWORD_AUTH",
            "ClientId": self._client_id,
            "AuthParameters": {"USERNAME": self._username, "PASSWORD": self._password},
        }
        headers = {
            "Content-Type": "application/x-amz-json-1.1",
            "X-Amz-Target": _INITIATE_AUTH_TARGET,
        }

        try:
            response = requests.post(
                self._idp_url, json=body, headers=headers, timeout=self._timeout_seconds
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as error:
            raise ExternalServiceUnavailableError(
                f"{self._idp_url} no respondio al autenticar"
            ) from error

        result = payload.get("AuthenticationResult") if isinstance(payload, dict) else None
        if not isinstance(result, dict):
            challenge = payload.get("ChallengeName") if isinstance(payload, dict) else None
            raise ExternalServiceUnavailableError(
                f"Cognito no devolvio un token (challenge: {challenge or 'desconocido'})"
            )

        token = result.get("IdToken")
        if not isinstance(token, str):
            raise ExternalServiceUnavailableError("Respuesta inesperada de Cognito: falta IdToken")

        expires_in = result.get("ExpiresIn", 0)
        if not isinstance(expires_in, int | float):
            expires_in = 0

        self._cached_token = token
        self._expires_at = time.monotonic() + max(expires_in - _EXPIRY_SAFETY_MARGIN_SECONDS, 0)
        return token
