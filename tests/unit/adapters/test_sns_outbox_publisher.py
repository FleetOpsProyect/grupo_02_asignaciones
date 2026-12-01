"""Pruebas de SnsOutboxPublisher: no toca AWS real, boto3 queda mockeado."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any
from unittest.mock import MagicMock, patch

from assignments.adapters.outbound.messaging.sns_outbox_publisher import SnsOutboxPublisher


@dataclass
class _FakePendingEvent:
    id: uuid.UUID
    event_type: str
    payload: dict[str, Any]


class _FakeOutboxRepository:
    def __init__(self, pending: list[_FakePendingEvent] | None = None) -> None:
        self.pending: list[_FakePendingEvent] = pending or []
        self.marked_published: list[uuid.UUID] = []

    def fetch_pending(self, limit: int) -> list[_FakePendingEvent]:
        return self.pending[:limit]

    def mark_published(self, event_ids: list[uuid.UUID]) -> None:
        self.marked_published.extend(event_ids)


def _event(event_type: str = "assignment_created_event") -> _FakePendingEvent:
    return _FakePendingEvent(
        id=uuid.uuid4(), event_type=event_type, payload={"event_type": event_type}
    )


def _build_publisher(
    repository: _FakeOutboxRepository,
) -> tuple[SnsOutboxPublisher, MagicMock]:
    with patch("assignments.adapters.outbound.messaging.sns_outbox_publisher.boto3") as boto3_mock:
        sns_client = MagicMock()
        boto3_mock.client.return_value = sns_client
        publisher = SnsOutboxPublisher(
            repository,
            topic_arn="arn:aws:sns:us-east-2:123456789012:fleetops_assignment_events",
            region_name="us-east-2",
        )
    return publisher, sns_client


def test_publish_pending_publishes_each_event_and_marks_it_published() -> None:
    event = _event()
    repository = _FakeOutboxRepository([event])
    publisher, sns_client = _build_publisher(repository)

    published = publisher.publish_pending()

    assert published == 1
    sns_client.publish.assert_called_once_with(
        TopicArn="arn:aws:sns:us-east-2:123456789012:fleetops_assignment_events",
        Message='{"event_type": "assignment_created_event"}',
        MessageAttributes={
            "event_type": {"DataType": "String", "StringValue": "assignment_created_event"}
        },
    )
    assert repository.marked_published == [event.id]


def test_publish_pending_skips_marking_an_event_that_fails_to_publish() -> None:
    ok_event = _event()
    failing_event = _event()
    repository = _FakeOutboxRepository([ok_event, failing_event])
    publisher, sns_client = _build_publisher(repository)
    sns_client.publish.side_effect = [None, RuntimeError("SNS no responde")]

    published = publisher.publish_pending()

    assert published == 1
    assert repository.marked_published == [ok_event.id]


def test_publish_pending_does_nothing_when_there_is_nothing_pending() -> None:
    repository = _FakeOutboxRepository([])
    publisher, sns_client = _build_publisher(repository)

    published = publisher.publish_pending()

    assert published == 0
    sns_client.publish.assert_not_called()
    assert repository.marked_published == []
