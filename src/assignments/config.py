"""Configuracion del servicio, leida de variables de entorno o de un archivo .env."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Variables de entorno soportadas por el arquetipo.

    BROKER_URL todavia no se agrega: el broker de eventos (Kafka o RabbitMQ)
    sigue por definir entre los equipos, asi que por ahora no hay adapter que
    la necesite.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ms-asignaciones"
    app_port: int = 8000
    log_level: str = "INFO"

    # Usamos credenciales genericas estándar de Postgres como default.
    # En runtime o Docker, Pydantic sobrescribirá esto automáticamente con tu DATABASE_URL real.
    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/assignments",
        validation_alias="DATABASE_URL",
    )

    redis_url: str | None = None

    database_pool_size: int = 5
    database_pool_timeout_seconds: int = 5

    # URL base de los servicios de Vehiculos y Conductores (otros microservicios
    # de FleetOps). None mientras no se conecten con un ambiente real: en ese
    # caso, crear una asignacion siempre falla con 503 (servicio no disponible).
    api_gate_way_url: str | None = Field(default=None, validation_alias="API_GATE_WAY_URL")
    # vehiculos_url: str | None = Field(default=None, validation_alias="VEHICULOS_URL")
    # conductores_url: str | None = Field(default=None, validation_alias="CONDUCTORES_URL")
    http_timeout_ms: int = Field(default=3000, validation_alias="HTTP_TIMEOUT_MS")
    # Temporalmente en True para usar IDs de ejemplo en Vehiculos mientras
    # /vehicles no este en el API Gateway. Poner en False al conectarlo.
    use_mock_vehicles: bool = Field(default=True, validation_alias="USE_MOCK_VEHICLES")

    # Credenciales M2M (OAuth2 client_credentials) del User Pool de Cognito
    # que protege el API Gateway. Sin las tres (url, client id y secret), las
    # llamadas a Vehiculos/Conductores se hacen sin token y el Gateway las
    # rechaza con 401, lo que termina en 503 para quien pide la asignacion.
    cognito_token_url: str | None = Field(default=None, validation_alias="COGNITO_TOKEN_URL")
    cognito_client_id: str | None = Field(default=None, validation_alias="COGNITO_CLIENT_ID")
    cognito_client_secret: str | None = Field(
        default=None, validation_alias="COGNITO_CLIENT_SECRET"
    )
    # Algunos User Pools exigen indicar el scope del resource server, p.ej.
    # "fleetops-api/read". Opcional: se omite del request si no se define.
    cognito_scope: str | None = Field(default=None, validation_alias="COGNITO_SCOPE")

    # Swagger UI queda deshabilitado por defecto (OWASP A05): no es necesario
    # exponerlo en produccion y reduce la superficie de ataque. Se habilita
    # explicitamente en desarrollo con ENABLE_SWAGGER=true.
    enable_swagger: bool = Field(default=False, validation_alias="ENABLE_SWAGGER")


def get_settings() -> Settings:
    """Construye la configuracion a partir del entorno actual."""
    return Settings()
