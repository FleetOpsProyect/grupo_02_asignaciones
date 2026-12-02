"""Traduce el mensaje crudo de route_started_event/route_completed_event
(Telemetria y Rutas, G6) al caso de uso HandleRouteEventUseCase."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from assignments.adapters.inbound.messaging.sqs_event_consumer import EventHandler
from assignments.application.use_cases.handle_route_event import (
    ROUTE_COMPLETED_EVENT,
    ROUTE_STARTED_EVENT,
    HandleRouteEventUseCase,
    RouteEvent,
)

logger = logging.getLogger(__name__)

_EXPECTED_EVENT_TYPES = {ROUTE_STARTED_EVENT, ROUTE_COMPLETED_EVENT}


def build_route_event_handler(use_case: HandleRouteEventUseCase) -> EventHandler:
    """Arma el handler que SqsEventConsumer invoca con cada mensaje ya parseado."""

    def handle(body: dict[str, Any]) -> None:
        event_type = body.get("event_type")
        if event_type not in _EXPECTED_EVENT_TYPES:
            logger.warning("Mensaje inesperado en la cola de rutas: event_type=%s", event_type)
            return

        data = body.get("data", {})
        try:
            event = RouteEvent(
                event_type=event_type,
                assignment_id=uuid.UUID(str(data["assignment_id"])),
                route_status=data.get("route_status"),
            )
        except (KeyError, ValueError):
            logger.exception("Payload invalido de %s: %s", event_type, body)
            return

        use_case.execute(event)

    return handle
