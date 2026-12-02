"""Consumidor generico de una cola SQS, en un hilo de fondo.

Hace long-polling, parsea el mensaje (con o sin el sobre de SNS, segun si la
suscripcion tiene "raw message delivery" activado) y lo pasa a un `handler`.
Borra el mensaje de la cola solo si el handler no lanza excepcion; si falla,
el mensaje vuelve a ser visible tras el VisibilityTimeout y, despues de los
reintentos que tenga configurados la cola (redrive policy), AWS lo manda solo
a su DLQ. Es el espejo inverso de SnsOutboxPublisher (lee de SQS en vez de
escribir a SNS).
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable
from typing import Any

import boto3

logger = logging.getLogger(__name__)

EventHandler = Callable[[dict[str, Any]], None]


class SqsEventConsumer:
    """Hace polling de una cola SQS y despacha cada mensaje a `handler`."""

    def __init__(
        self,
        queue_url: str,
        region_name: str,
        handler: EventHandler,
        poll_wait_seconds: int = 20,
        max_messages: int = 10,
    ) -> None:
        self._queue_url = queue_url
        self._handler = handler
        self._poll_wait_seconds = poll_wait_seconds
        self._max_messages = max_messages
        self._sqs_client = boto3.client("sqs", region_name=region_name)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Arranca el hilo de fondo. Se llama una sola vez al crear la app."""
        queue_name = self._queue_url.rsplit("/", 1)[-1]
        self._thread = threading.Thread(
            target=self._run, name=f"sqs-consumer-{queue_name}", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """Detiene el hilo de fondo (usado en pruebas y en un shutdown limpio)."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=self._poll_wait_seconds + 1)

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.poll_once()
            except Exception:
                logger.exception("Fallo haciendo polling de %s", self._queue_url)
                self._stop_event.wait(1)

    def poll_once(self) -> int:
        """Recibe y procesa un lote de mensajes. Devuelve cuantos se procesaron bien."""
        response = self._sqs_client.receive_message(
            QueueUrl=self._queue_url,
            MaxNumberOfMessages=self._max_messages,
            WaitTimeSeconds=self._poll_wait_seconds,
        )
        processed = 0
        for message in response.get("Messages", []):
            if self._handle_message(message):
                processed += 1
        return processed

    def _handle_message(self, message: dict[str, Any]) -> bool:
        try:
            body = _parse_message_body(message["Body"])
            self._handler(body)
        except Exception:
            logger.exception(
                "Fallo procesando mensaje %s de %s, se reintenta despues",
                message.get("MessageId"),
                self._queue_url,
            )
            return False
        self._sqs_client.delete_message(
            QueueUrl=self._queue_url, ReceiptHandle=message["ReceiptHandle"]
        )
        return True


def _parse_message_body(raw_body: str) -> dict[str, Any]:
    """Devuelve el evento real, desempacando el sobre de SNS si no vino en raw delivery."""
    body: Any = json.loads(raw_body)
    if not isinstance(body, dict):
        return {}
    if body.get("Type") == "Notification" and "Message" in body:
        inner: Any = json.loads(body["Message"])
        return inner if isinstance(inner, dict) else {}
    return body
