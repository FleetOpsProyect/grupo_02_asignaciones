"""Traduce el mensaje crudo de vehicle_status_changed_event (Vehiculos, G7)
al caso de uso HandleVehicleStatusChangedEventUseCase."""

from __future__ import annotations

import logging
from typing import Any

from assignments.adapters.inbound.messaging.sqs_event_consumer import EventHandler
from assignments.application.use_cases.handle_vehicle_status_event import (
    HandleVehicleStatusChangedEventUseCase,
    VehicleStatusChangedEvent,
)

logger = logging.getLogger(__name__)

_EXPECTED_EVENT_TYPE = "vehicle_status_changed_event"


def build_vehicle_event_handler(use_case: HandleVehicleStatusChangedEventUseCase) -> EventHandler:
    """Arma el handler que SqsEventConsumer invoca con cada mensaje ya parseado."""

    def handle(body: dict[str, Any]) -> None:
        event_type = body.get("event_type")
        if event_type != _EXPECTED_EVENT_TYPE:
            logger.warning("Mensaje inesperado en la cola de vehiculos: event_type=%s", event_type)
            return

        data = body.get("data", {})
        try:
            event = VehicleStatusChangedEvent(
                vehicle_id=str(data["vehicle_id"]),
                is_assignable=bool(data["is_assignable"]),
            )
        except KeyError:
            logger.exception("Payload invalido de vehicle_status_changed_event: %s", body)
            return

        use_case.execute(event)

    return handle
