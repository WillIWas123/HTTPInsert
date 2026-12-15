"""Transport abstraction.

A transport turns a :class:`~httpinsert.request.Request` into a
:class:`Response`. The default is :class:`~httpinsert.transport.requests_transport.RequestsTransport`,
but the interface is deliberately tiny so you can drop in raw sockets, httpx,
HTTP/2, etc. without touching the rest of the library.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Response:
    status: Optional[int] = None
    headers: dict = field(default_factory=dict)
    body: bytes = b""
    elapsed_ms: float = 0.0
    error: Optional[BaseException] = None
    raw: object = None  # underlying library response, if any

    @property
    def ok(self) -> bool:
        return self.error is None and self.status is not None

    def __repr__(self) -> str:
        if self.error is not None:
            return f"<Response error={self.error!r}>"
        return f"<Response {self.status} {len(self.body)}b {self.elapsed_ms:.0f}ms>"


class Transport:
    """Base class for transports."""

    def send(self, request, **kwargs) -> Response:  # pragma: no cover - abstract
        raise NotImplementedError

    # convenience for subclasses
    @staticmethod
    def _timed(fn, *args, **kwargs):
        start = time.perf_counter()
        try:
            result = fn(*args, **kwargs)
            return result, (time.perf_counter() - start) * 1000, None
        except Exception as exc:  # noqa: BLE001
            return None, (time.perf_counter() - start) * 1000, exc
