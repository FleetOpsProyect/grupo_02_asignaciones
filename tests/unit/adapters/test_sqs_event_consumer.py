"""Pruebas de SqsEventConsumer: no toca AWS real, boto3 queda mockeado."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock, patch

from assignments.adapters.inbound.messaging.sqs_event_consumer import SqsEventConsumer

_QUEUE_URL = "https://sqs.us-east-2.amazonaws.com/292759602254/assignments_incident_queue"


def _build_consumer(handler: Any) -> tuple[SqsEventConsumer, MagicMock]:
    with patch("assignments.adapters.inbound.messaging.sqs_event_consumer.boto3") as boto3_mock:
        sqs_client = MagicMock()
        boto3_mock.client.return_value = sqs_client
        consumer = SqsEventConsumer(_QUEUE_URL, region_name="us-east-2", handler=handler)
    return consumer, sqs_client


def _sqs_message(body: dict[str, Any], message_id: str = "msg-1") -> dict[str, Any]:
    return {
        "MessageId": message_id,
        "ReceiptHandle": f"receipt-{message_id}",
        "Body": json.dumps(body),
    }


def test_poll_once_handles_a_raw_message_and_deletes_it() -> None:
    received: list[dict[str, Any]] = []
    message = _sqs_message({"event_type": "severe_incident_reported_event"})
    consumer, sqs_client = _build_consumer(received.append)
    sqs_client.receive_message.return_value = {"Messages": [message]}

    processed = consumer.poll_once()

    assert processed == 1
    assert received == [{"event_type": "severe_incident_reported_event"}]
    sqs_client.delete_message.assert_called_once_with(
        QueueUrl=_QUEUE_URL, ReceiptHandle="receipt-msg-1"
    )


def test_poll_once_unwraps_the_sns_envelope_when_raw_delivery_is_off() -> None:
    received: list[dict[str, Any]] = []
    inner_event = {"event_type": "vehicle_status_changed_event", "data": {"vehicle_id": "veh-1"}}
    wrapped_body = {
        "Type": "Notification",
        "MessageId": "sns-1",
        "Message": json.dumps(inner_event),
    }
    message = _sqs_message(wrapped_body)
    consumer, sqs_client = _build_consumer(received.append)
    sqs_client.receive_message.return_value = {"Messages": [message]}

    consumer.poll_once()

    assert received == [inner_event]


def test_poll_once_does_not_delete_a_message_whose_handler_raises() -> None:
    def failing_handler(_body: dict[str, Any]) -> None:
        raise RuntimeError("fallo procesando")

    message = _sqs_message({"event_type": "x"})
    consumer, sqs_client = _build_consumer(failing_handler)
    sqs_client.receive_message.return_value = {"Messages": [message]}

    processed = consumer.poll_once()

    assert processed == 0
    sqs_client.delete_message.assert_not_called()


def test_poll_once_does_nothing_when_there_are_no_messages() -> None:
    consumer, sqs_client = _build_consumer(lambda _body: None)
    sqs_client.receive_message.return_value = {}

    processed = consumer.poll_once()

    assert processed == 0
    sqs_client.delete_message.assert_not_called()


def test_poll_once_processes_each_message_independently() -> None:
    received: list[dict[str, Any]] = []

    def handler(body: dict[str, Any]) -> None:
        if body["event_type"] == "bad":
            raise RuntimeError("fallo con este")
        received.append(body)

    messages = [
        _sqs_message({"event_type": "ok-1"}, message_id="m1"),
        _sqs_message({"event_type": "bad"}, message_id="m2"),
        _sqs_message({"event_type": "ok-2"}, message_id="m3"),
    ]
    consumer, sqs_client = _build_consumer(handler)
    sqs_client.receive_message.return_value = {"Messages": messages}

    processed = consumer.poll_once()

    assert processed == 2
    assert received == [{"event_type": "ok-1"}, {"event_type": "ok-2"}]
    assert sqs_client.delete_message.call_count == 2
