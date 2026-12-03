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
    # URL directa (IP:puerto) del servicio de Vehiculos, sin pasar por el API
    # Gateway: asi lo definio el equipo de Vehiculos para las llamadas entre
    # microservicios (el Gateway queda solo para el cliente externo). Si se
    # deja vacio, se usa API_GATE_WAY_URL como fallback.
    vehicles_base_url: str | None = Field(default=None, validation_alias="VEHICLES_BASE_URL")
    # Llave que exige Vehiculos (header X-Api-Key) para las llamadas directas
    # a VEHICLES_BASE_URL. No aplica cuando se consulta via API Gateway (ahi
    # se usa el token de Cognito, no esta llave).
    vehicles_api_key: str | None = Field(default=None, validation_alias="VEHICLES_API_KEY")
    http_timeout_ms: int = Field(default=3000, validation_alias="HTTP_TIMEOUT_MS")
    # Temporalmente en True para usar IDs de ejemplo en Vehiculos. Vehiculos
    # ya tiene /vehicles real (ver VEHICLES_BASE_URL); poner en False cuando
    # se conecte en cada ambiente (local/EC2).
    use_mock_vehicles: bool = Field(default=True, validation_alias="USE_MOCK_VEHICLES")

    # Credenciales para autenticar contra Cognito (USER_PASSWORD_AUTH) y
    # obtener el ID token que el API Gateway exige como Bearer. No hay un
    # flujo M2M real: se usan las credenciales de un usuario de prueba del
    # rol que el autorizador Lambda tenga habilitado para las rutas que este
    # servicio necesita (/drivers, /vehicles). Sin las tres (client id,
    # usuario y clave), las llamadas van sin token y el Gateway responde 401,
    # lo que termina en 503 para quien pide la asignacion.
    cognito_idp_url: str = Field(
        default="https://cognito-idp.us-east-1.amazonaws.com/",
        validation_alias="COGNITO_IDP_URL",
    )
    cognito_client_id: str | None = Field(default=None, validation_alias="COGNITO_CLIENT_ID")
    cognito_username: str | None = Field(default=None, validation_alias="COGNITO_USERNAME")
    cognito_password: str | None = Field(default=None, validation_alias="COGNITO_PASSWORD")

    # Topic SNS donde este servicio publica assignment_created_event e
    # interrupted_assignment_event (fleetops_assignment_events). Sin
    # SNS_TOPIC_ARN, los eventos se guardan en outbox_events pero no se
    # publican: util para correr local sin credenciales de AWS. En el EC2 la
    # autenticacion contra SNS es por el IAM Role de la instancia, no por
    # llaves en este archivo.
    aws_region: str = Field(default="us-east-2", validation_alias="AWS_REGION")
    sns_topic_arn: str | None = Field(default=None, validation_alias="SNS_TOPIC_ARN")
    outbox_poll_interval_seconds: float = Field(
        default=5.0, validation_alias="OUTBOX_POLL_INTERVAL_SECONDS"
    )

    # Colas SQS de entrada, una por microservicio publicador. Sin su URL, el
    # consumidor correspondiente simplemente no arranca (igual que
    # UnconfiguredDirectory con Vehiculos/Conductores): util para correr
    # local sin credenciales de AWS, y para activar cada una cuando este
    # lista del otro lado sin tocar codigo.
    sqs_incident_queue_url: str | None = Field(
        default=None, validation_alias="SQS_INCIDENT_QUEUE_URL"
    )
    sqs_routes_queue_url: str | None = Field(default=None, validation_alias="SQS_ROUTES_QUEUE_URL")
    sqs_vehicles_queue_url: str | None = Field(
        default=None, validation_alias="SQS_VEHICLES_QUEUE_URL"
    )
    sqs_poll_wait_seconds: int = Field(default=20, validation_alias="SQS_POLL_WAIT_SECONDS")

    # Swagger UI queda deshabilitado por defecto (OWASP A05): no es necesario
    # exponerlo en produccion y reduce la superficie de ataque. Se habilita
    # explicitamente en desarrollo con ENABLE_SWAGGER=true.
    enable_swagger: bool = Field(default=False, validation_alias="ENABLE_SWAGGER")


def get_settings() -> Settings:
    """Construye la configuracion a partir del entorno actual."""
    return Settings()
