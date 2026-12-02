"""Consumidores de eventos de otros microservicios (rutas, telemetria, incidentes)."""

from assignments.adapters.inbound.messaging.incident_event_handler import (
    build_incident_event_handler,
)
from assignments.adapters.inbound.messaging.route_event_handler import build_route_event_handler
from assignments.adapters.inbound.messaging.sqs_event_consumer import EventHandler, SqsEventConsumer
from assignments.adapters.inbound.messaging.vehicle_event_handler import build_vehicle_event_handler

__all__ = [
    "EventHandler",
    "SqsEventConsumer",
    "build_incident_event_handler",
    "build_route_event_handler",
    "build_vehicle_event_handler",
]
