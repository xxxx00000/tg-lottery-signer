"""Stateless external forwarding adapters (UDP datagram and HTTP POST callback)."""

import asyncio
import json
import logging
from typing import Any, Mapping, Optional

import httpx

from tg_signer.config import HttpCallback, UDPForward

logger = logging.getLogger("tg-signer")


class _UDPProtocol(asyncio.DatagramProtocol):
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        transport.sendto(self.payload)  # type: ignore[attr-defined]
        transport.close()


def serialize_message_payload(message: Any) -> bytes:
    """Serialize a Pyrogram message or plain object into guaranteed valid UTF-8 JSON."""
    raw = str(message)
    try:
        json.loads(raw)
        return raw.encode("utf-8")
    except (ValueError, TypeError):
        fallback = {
            "id": getattr(message, "id", None),
            "text": getattr(message, "text", None) or getattr(message, "caption", None),
            "raw": raw,
        }
        return json.dumps(fallback, ensure_ascii=False).encode("utf-8")


async def udp_forward(
    target: UDPForward, message: Any, *, timeout: float = 5.0
) -> None:
    loop = asyncio.get_running_loop()
    payload = serialize_message_payload(message)
    transport, _ = await asyncio.wait_for(
        loop.create_datagram_endpoint(
            lambda: _UDPProtocol(payload),
            remote_addr=(target.host, target.port),
        ),
        timeout=timeout,
    )
    transport.close()


async def http_api_callback(
    target: HttpCallback,
    message: Any,
    *,
    timeout: float = 10.0,
    client: Optional[httpx.AsyncClient] = None,
) -> httpx.Response:
    headers: dict[str, str] = dict(target.headers or {})
    if not any(k.lower() == "content-type" for k in headers):
        headers["Content-Type"] = "application/json; charset=utf-8"
    payload = serialize_message_payload(message)
    if client is not None:
        resp = await client.request(
            method=target.method,
            url=str(target.url),
            content=payload,
            headers=headers,
            timeout=timeout,
        )
        return resp
    async with httpx.AsyncClient(timeout=timeout) as owned_client:
        return await owned_client.request(
            method=target.method,
            url=str(target.url),
            content=payload,
            headers=headers,
        )


def log_background_task_error(
    task: asyncio.Task, label: str = "external_forward"
) -> None:
    try:
        exc = task.exception()
    except asyncio.CancelledError:
        return
    if exc is not None:
        logger.warning("%s background task failed: %s", label, exc)


def copy_headers(headers: Optional[Mapping[str, str]]) -> dict[str, str]:
    return dict(headers or {})
