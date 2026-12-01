"""Publicador de fondo: lee `outbox_events` pendientes y los manda a SNS.

Corre en un hilo de fondo del mismo proceso. El Dockerfile arranca gunicorn
con un solo worker (`--bind ... --threads 4`, sin `--workers`), asi que un
solo hilo de publicacion es suficiente: no hay riesgo de que dos procesos
publiquen el mismo evento dos veces.
"""

from __future__ import annotations

import json
import logging
import threading
import uuid
from collections.abc import Sequence
from typing import Any, Protocol

import boto3

logger = logging.getLogger(__name__)


class _PendingEvent(Protocol):
    """Atributos de solo lectura: asi calzan tanto dataclasses frozen como fakes de prueba."""

    @property
    def id(self) -> uuid.UUID: ...
    @property
    def event_type(self) -> str: ...
    @property
    def payload(self) -> dict[str, Any]: ...


class _OutboxRepository(Protocol):
    def fetch_pending(self, limit: int) -> Sequence[_PendingEvent]: ...

    def mark_published(self, event_ids: list[uuid.UUID]) -> None: ...


class SnsOutboxPublisher:
    """Publica a SNS los eventos pendientes de `outbox_events`, en un hilo de fondo."""

    def __init__(
        self,
        outbox_repository: _OutboxRepository,
        topic_arn: str,
        region_name: str,
        poll_interval_seconds: float = 5.0,
        batch_size: int = 20,
    ) -> None:
        self._outbox_repository = outbox_repository
        self._topic_arn = topic_arn
        self._poll_interval_seconds = poll_interval_seconds
        self._batch_size = batch_size
        self._sns_client = boto3.client("sns", region_name=region_name)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Arranca el hilo de fondo. Se llama una sola vez al crear la app."""
        self._thread = threading.Thread(target=self._run, name="sns-outbox-publisher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Detiene el hilo de fondo (usado en pruebas y en un shutdown limpio)."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=self._poll_interval_seconds + 1)

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.publish_pending()
            except Exception:
                logger.exception("Fallo publicando eventos pendientes del outbox")
            self._stop_event.wait(self._poll_interval_seconds)

    def publish_pending(self) -> int:
        """Publica un lote de eventos pendientes a SNS. Devuelve cuantos se publicaron."""
        pending = self._outbox_repository.fetch_pending(self._batch_size)
        published_ids: list[uuid.UUID] = []
        for event in pending:
            try:
                self._sns_client.publish(
                    TopicArn=self._topic_arn,
                    Message=json.dumps(event.payload),
                    MessageAttributes={
                        "event_type": {"DataType": "String", "StringValue": event.event_type}
                    },
                )
                published_ids.append(event.id)
            except Exception:
                logger.exception(
                    "Fallo publicando %s (event_id=%s), se reintenta despues",
                    event.event_type,
                    event.id,
                )
        self._outbox_repository.mark_published(published_ids)
        return len(published_ids)
