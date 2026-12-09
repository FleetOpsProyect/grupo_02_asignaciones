"""Composition root del microservicio: construye create_app() cableando adapters.

Reglas de capas que el equipo debe respetar al llenar domain/ y application/:

- `domain/` y `application/` no importan Flask, SQLAlchemy, redis ni nada de
  `adapters/`. El nucleo de negocio es independiente de la tecnologia.
- Los casos de uso (`application/use_cases/`) reciben sus dependencias por
  constructor, tipadas con los puertos (`typing.Protocol`) definidos en
  `application/ports/`, nunca con las clases concretas de los adapters.
- Solo este modulo (`main.py`) conoce a la vez los adapters concretos y los
  casos de uso: es el unico lugar donde se decide que implementacion concreta
  satisface cada puerto.
"""

from __future__ import annotations

from flask import Flask
from flask_smorest import Api
from flask_talisman import Talisman
from prometheus_flask_exporter import PrometheusMetrics
from sqlalchemy.orm import Session, sessionmaker
from werkzeug.middleware.proxy_fix import ProxyFix

from assignments.adapters.inbound.http.assignments import blp as assignments_blp
from assignments.adapters.inbound.http.errors import register_error_handlers
from assignments.adapters.inbound.http.health import HealthCheck
from assignments.adapters.inbound.http.health import blp as health_blp
from assignments.adapters.inbound.http.middleware import register_correlation_id
from assignments.adapters.inbound.http.rate_limit import limiter
from assignments.adapters.inbound.messaging import (
    SqsEventConsumer,
    build_incident_event_handler,
    build_route_event_handler,
    build_vehicle_event_handler,
)
from assignments.adapters.outbound.auth import CognitoM2MTokenProvider
from assignments.adapters.outbound.cache import build_cache_health_check, build_redis_client
from assignments.adapters.outbound.http_clients import (
    HttpDriverDirectory,
    HttpVehicleDirectory,
    StubVehicleDirectory,
    TokenProvider,
    UnconfiguredDirectory,
)
from assignments.adapters.outbound.messaging import AssignmentEventFactory, SnsOutboxPublisher
from assignments.adapters.outbound.persistence import (
    SqlAlchemyAssignmentRepository,
    SqlAlchemyOutboxRepository,
    SqlAlchemyVehicleBlockRepository,
    build_engine,
    build_session_factory,
)
from assignments.adapters.outbound.persistence.health import build_database_health_check
from assignments.application.ports.assignment_repository import AssignmentRepository
from assignments.application.ports.fleet_directory import DriverDirectoryPort, VehicleDirectoryPort
from assignments.application.ports.vehicle_block_repository import VehicleBlockRepository
from assignments.application.use_cases.create_assignment import CreateAssignmentUseCase
from assignments.application.use_cases.get_assignment import GetAssignmentUseCase
from assignments.application.use_cases.handle_incident_event import (
    HandleSevereIncidentEventUseCase,
)
from assignments.application.use_cases.handle_route_event import HandleRouteEventUseCase
from assignments.application.use_cases.handle_vehicle_status_event import (
    HandleVehicleStatusChangedEventUseCase,
)
from assignments.application.use_cases.list_assignments import ListAssignmentsUseCase
from assignments.config import Settings, get_settings
from assignments.logging_setup import configure_logging


def create_app(
    settings: Settings | None = None,
    readiness_checks: list[HealthCheck] | None = None,
) -> Flask:
    """Construye la aplicacion Flask del microservicio.

    `readiness_checks` permite inyectar verificaciones falsas en las pruebas
    unitarias de /ready. Si se omite, se construyen a partir de la
    configuracion real: PostgreSQL siempre, y Redis solo si REDIS_URL esta
    definido.
    """
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    # API REST stateless basada en tokens Bearer (no usa cookies ni sesiones de navegador)
    app = Flask(__name__)  # nosonar: S4502

    # Nginx (reverse proxy HTTPS delante del contenedor) hace que Flask solo
    # vea su IP local como remitente de cada request. Sin este middleware, el
    # rate limiter (ver rate_limit.py) y los logs tomarian 127.0.0.1 para todo
    # el trafico real. x_for/x_proto/x_host=1 porque solo confiamos un salto
    # de proxy (el propio nginx de esta misma instancia).
    app.wsgi_app = ProxyFix(  # type: ignore[method-assign]
        app.wsgi_app, x_for=1, x_proto=1, x_host=1
    )

    app.config["SERVICE_NAME"] = settings.app_name
    app.config["API_TITLE"] = settings.app_name
    app.config["API_VERSION"] = "v1"
    app.config["OPENAPI_VERSION"] = "3.0.3"
    app.config["OPENAPI_URL_PREFIX"] = "/"
    if settings.enable_swagger:
        app.config["OPENAPI_SWAGGER_UI_PATH"] = "/swagger-ui"
        app.config["OPENAPI_SWAGGER_UI_URL"] = "https://cdn.jsdelivr.net/npm/swagger-ui-dist/"

    engine = build_engine(settings)

    if readiness_checks is None:
        readiness_checks = [build_database_health_check(engine)]
        redis_client = build_redis_client(settings)
        cache_check = build_cache_health_check(redis_client)
        if cache_check is not None:
            readiness_checks.append(cache_check)
    app.config["READINESS_CHECKS"] = readiness_checks

    session_factory = build_session_factory(engine)
    repository = SqlAlchemyAssignmentRepository(session_factory)
    vehicle_directory = _build_vehicle_directory(settings)
    driver_directory = _build_driver_directory(settings)
    vehicle_block_repository = SqlAlchemyVehicleBlockRepository(session_factory)
    event_publisher = AssignmentEventFactory()

    app.config["CREATE_ASSIGNMENT_USE_CASE"] = CreateAssignmentUseCase(
        repository, vehicle_directory, driver_directory, event_publisher, vehicle_block_repository
    )
    app.config["GET_ASSIGNMENT_USE_CASE"] = GetAssignmentUseCase(repository)
    app.config["LIST_ASSIGNMENTS_USE_CASE"] = ListAssignmentsUseCase(repository)

    outbox_publisher = _build_outbox_publisher(settings, session_factory)
    if outbox_publisher is not None:
        outbox_publisher.start()
    app.config["OUTBOX_PUBLISHER"] = outbox_publisher

    event_consumers = _build_event_consumers(
        settings,
        repository,
        driver_directory,
        vehicle_directory,
        vehicle_block_repository,
        event_publisher,
    )
    for consumer in event_consumers:
        consumer.start()
    app.config["EVENT_CONSUMERS"] = event_consumers

    register_correlation_id(app)

    # OWASP A05: headers de seguridad estandar (X-Content-Type-Options,
    # X-Frame-Options, Strict-Transport-Security...). Sin CSP propia (None)
    # porque bloquearia el CDN de Swagger UI; y sin forzar HTTPS en la app
    # porque ese TLS lo termina API Gateway, no este proceso.
    Talisman(app, content_security_policy=None, force_https=False)

    limiter.init_app(app)

    PrometheusMetrics(app)

    api = Api(app)
    api.register_blueprint(health_blp)
    api.register_blueprint(assignments_blp)

    # Se registra al final: flask-smorest instala su propio manejador de
    # HTTPException al construir Api(app), y Flask usa el ultimo registrado
    # para cada tipo de excepcion. Esto asegura que prevalezca el formato de
    # error estandar de FleetOps sobre el de flask-smorest.
    register_error_handlers(app)

    return app


def _build_token_provider(settings: Settings) -> TokenProvider | None:
    """Construye el proveedor de tokens de Cognito si hay credenciales completas.

    Sin `client_id`, `username` y `password` configurados, devuelve None: los
    clientes HTTP llaman al API Gateway sin header Authorization.
    """
    if not (settings.cognito_client_id and settings.cognito_username and settings.cognito_password):
        return None
    return CognitoM2MTokenProvider(
        idp_url=settings.cognito_idp_url,
        client_id=settings.cognito_client_id,
        username=settings.cognito_username,
        password=settings.cognito_password,
        timeout_seconds=settings.http_timeout_ms / 1000,
    )


def _build_outbox_publisher(
    settings: Settings, session_factory: sessionmaker[Session]
) -> SnsOutboxPublisher | None:
    """Construye el publicador de fondo a SNS si hay topic configurado.

    Sin `SNS_TOPIC_ARN`, los eventos quedan guardados en `outbox_events` sin
    publicarse: util para correr local sin credenciales de AWS.
    """
    if not settings.sns_topic_arn:
        return None
    outbox_repository = SqlAlchemyOutboxRepository(session_factory)
    return SnsOutboxPublisher(
        outbox_repository,
        topic_arn=settings.sns_topic_arn,
        region_name=settings.aws_region,
        poll_interval_seconds=settings.outbox_poll_interval_seconds,
    )


def _build_vehicle_directory(settings: Settings) -> VehicleDirectoryPort:
    if settings.use_mock_vehicles:
        return StubVehicleDirectory()
    # VEHICLES_BASE_URL (IP:puerto directa de Vehiculos) tiene prioridad
    # sobre el API Gateway. La llamada directa se autentica con X-Api-Key,
    # no con el token de Cognito que exige el Gateway.
    if settings.vehicles_base_url:
        return HttpVehicleDirectory(
            settings.vehicles_base_url,
            settings.http_timeout_ms / 1000,
            api_key=settings.vehicles_api_key,
        )
    if not settings.api_gate_way_url:
        return UnconfiguredDirectory("Vehiculos")
    return HttpVehicleDirectory(
        settings.api_gate_way_url,
        settings.http_timeout_ms / 1000,
        token_provider=_build_token_provider(settings),
    )


def _build_driver_directory(settings: Settings) -> DriverDirectoryPort:
    if not settings.api_gate_way_url:
        return UnconfiguredDirectory("Conductores")
    return HttpDriverDirectory(
        settings.api_gate_way_url,
        settings.http_timeout_ms / 1000,
        token_provider=_build_token_provider(settings),
    )


def _build_event_consumers(
    settings: Settings,
    repository: AssignmentRepository,
    driver_directory: DriverDirectoryPort,
    vehicle_directory: VehicleDirectoryPort,
    vehicle_block_repository: VehicleBlockRepository,
    event_publisher: AssignmentEventFactory,
) -> list[SqsEventConsumer]:
    """Construye un consumidor de fondo por cada cola SQS configurada.

    Sin la URL de una cola, su consumidor correspondiente simplemente no se
    crea (igual que UnconfiguredDirectory con Vehiculos/Conductores): asi se
    puede activar cada evento (Incidentes, Telemetria, Vehiculos) por separado,
    a medida que el otro equipo confirme su suscripcion SNS->SQS, sin tocar
    codigo.
    """
    consumers: list[SqsEventConsumer] = []

    if settings.sqs_incident_queue_url:
        incident_use_case = HandleSevereIncidentEventUseCase(
            repository,
            event_publisher,
            driver_directory,
            vehicle_directory,
            vehicle_block_repository,
        )
        consumers.append(
            SqsEventConsumer(
                settings.sqs_incident_queue_url,
                settings.aws_region,
                build_incident_event_handler(incident_use_case),
                poll_wait_seconds=settings.sqs_poll_wait_seconds,
            )
        )

    if settings.sqs_routes_queue_url:
        route_use_case = HandleRouteEventUseCase(repository)
        consumers.append(
            SqsEventConsumer(
                settings.sqs_routes_queue_url,
                settings.aws_region,
                build_route_event_handler(route_use_case),
                poll_wait_seconds=settings.sqs_poll_wait_seconds,
            )
        )

    if settings.sqs_vehicles_queue_url:
        vehicle_use_case = HandleVehicleStatusChangedEventUseCase(vehicle_block_repository)
        consumers.append(
            SqsEventConsumer(
                settings.sqs_vehicles_queue_url,
                settings.aws_region,
                build_vehicle_event_handler(vehicle_use_case),
                poll_wait_seconds=settings.sqs_poll_wait_seconds,
            )
        )

    return consumers
