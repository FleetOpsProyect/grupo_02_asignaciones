"""Traduce el mensaje crudo de severe_incident_reported_event (Incidentes,
G5) al caso de uso HandleSevereIncidentEventUseCase."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from assignments.adapters.inbound.messaging.sqs_event_consumer import EventHandler
from assignments.application.use_cases.handle_incident_event import (
    HandleSevereIncidentEventUseCase,
    SevereIncidentReportedEvent,
)

logger = logging.getLogger(__name__)

_EXPECTED_EVENT_TYPE = "severe_incident_reported_event"


def build_incident_event_handler(use_case: HandleSevereIncidentEventUseCase) -> EventHandler:
    """Arma el handler que SqsEventConsumer invoca con cada mensaje ya parseado."""

    def handle(body: dict[str, Any]) -> None:
        event_type = body.get("event_type")
        if event_type != _EXPECTED_EVENT_TYPE:
            logger.warning("Mensaje inesperado en la cola de incidentes: event_type=%s", event_type)
            return

        data = body.get("data", {})
        try:
            event = SevereIncidentReportedEvent(
                incident_id=str(data["incident_id"]),
                assignment_id=uuid.UUID(str(data["assignment_id"])),
                correlation_id=body.get("correlation_id"),
            )
        except (KeyError, ValueError):
            logger.exception("Payload invalido de severe_incident_reported_event: %s", body)
            return

        use_case.execute(event)

    return handle
