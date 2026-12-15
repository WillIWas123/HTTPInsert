"""The mutable :class:`Request` and helpers to build one.

A ``Request`` is a plain data holder (method, url, headers, body, host,
version) plus a ``send`` that defers to a pluggable transport. Insertion logic
lives elsewhere and always works on a ``copy()`` so the original is untouched.
"""

from __future__ import annotations

from typing import Optional
from urllib.parse import urlsplit

from .headers import Headers
from .transport import RequestsTransport, Transport


def _as_bytes(body) -> Optional[bytes]:
    if body is None or body == [] or body == "":
        return None
    if isinstance(body, bytes):
        return body
    if isinstance(body, str):
        return body.encode("utf-8", "surrogateescape")
    return bytes(body)


class Request:
    def __init__(self, method="GET", url="", headers=None, body=None, host=None,
                 version="HTTP/1.1", scheme=None, sni=None,
                 transport: Optional[Transport] = None, framing="auto"):
        if framing not in ("auto", "preserve"):
            raise ValueError("framing must be auto or preserve")
        self.raw_transfer_encoded = False
        self.framing = framing
        self.method = method
        self.url = url
        self.headers = headers if isinstance(headers, Headers) else Headers(headers)
        self.body = _as_bytes(body)
        parts = urlsplit(url) if url else None
        self.host = host or (parts.netloc if parts else None)
        self.scheme = scheme or (parts.scheme if parts else "https")
        # Transports decide whether they support the requested version.
        self.version = version or "HTTP/1.1"
        # TLS SNI override; None means "derive it from the URL host as usual".
        self.sni = sni
        self.transport: Transport = transport or _DEFAULT_TRANSPORT

    # -- cookies (parsed from the Cookie header) ------------------------------
    @property
    def cookies(self) -> dict:
        out: dict[str, str] = {}
        raw = self.headers.get("Cookie", "")
        for chunk in raw.split(";"):
            chunk = chunk.strip()
            if "=" in chunk:
                k, v = chunk.split("=", 1)
                out[k.strip()] = v
        return out

    def cookie_pairs(self) -> list[tuple[str, str]]:
        pairs = []
        raw = self.headers.get("Cookie", "")
        for chunk in raw.split(";"):
            chunk = chunk.strip()
            if "=" in chunk:
                k, v = chunk.split("=", 1)
                pairs.append((k.strip(), v))
        return pairs

    # -- lifecycle ------------------------------------------------------------
    def copy(self) -> "Request":
        r = Request(method=self.method, url=self.url, headers=self.headers.copy(),
                    body=self.body, host=self.host, version=self.version,
                    scheme=self.scheme, sni=self.sni, transport=self.transport, framing=self.framing)
        r.raw_transfer_encoded = self.raw_transfer_encoded
        return r

    def send(self, insertions=None, **kwargs):
        """Apply *insertions* to a copy and dispatch it through the transport."""
        from .insertion import apply_insertions  # avoid import cycle
        req = apply_insertions(self, insertions) if insertions else self.copy()
        return self.transport.send(req, **kwargs)

    def __str__(self) -> str:
        line = f"{self.method} {self.url} {self.version}"
        head = "".join(f"{k}: {v}\n" for k, v in self.headers.items())
        body = self.body.decode("utf-8", "surrogateescape") if self.body else ""
        host_line = "" if "Host" in self.headers else f"Host: {self.host}\n"
        return f"{line}\n{host_line}{head}\n{body}"

    def __repr__(self) -> str:
        return f"<Request {self.method} {self.url}>"


_DEFAULT_TRANSPORT = RequestsTransport()


def set_default_transport(transport: Transport) -> None:
    global _DEFAULT_TRANSPORT
    _DEFAULT_TRANSPORT = transport


# -- constructors ------------------------------------------------------------
def raw_request(scheme: str, data: bytes, transport: Optional[Transport] = None,
                sni: Optional[str] = None, framing="auto") -> Optional["Request"]:
    """Parse a raw HTTP/1.x request (as captured by a proxy) into a Request."""
    if isinstance(data, str):
        data = data.encode("utf-8", "surrogateescape")
    # Split the envelope first; body bytes must never undergo newline conversion.
    import re
    separator = re.search(br"\r?\n\r?\n", data)
    envelope = data[:separator.start()] if separator else data
    body = data[separator.end():] if separator else None
    lines = envelope.replace(b"\r\n", b"\n").split(b"\n")
    method, path, version = lines[0].decode("latin-1").split()
    headers = Headers()
    host = None
    for line in lines[1:]:
        key, _, value = line.partition(b":")
        key_s = key.strip().decode("latin-1")
        value_s = value.strip().decode("latin-1")
        if key_s.lower() == "host":
            host = value_s
        headers.add(key_s, value_s)
    if host is None:
        return None
    url = path if path.startswith(("http://", "https://")) else f"{scheme}://{host}{path}"
    request = Request(method=method, url=url, headers=headers, body=body, host=host,
                      version=version, scheme=scheme, sni=sni, transport=transport, framing=framing)
    request.raw_transfer_encoded = "Transfer-Encoding" in headers
    return request



def requests_request(request, transport: Optional[Transport] = None) -> "Request":
    """Adapt a ``requests.Request`` / ``PreparedRequest`` into our Request."""
    body = getattr(request, "data", None)
    if body in (None, []):
        body = getattr(request, "body", None)
    return Request(method=request.method, url=request.url, headers=request.headers,
                   body=body, transport=transport)


def manual_request(scheme, method, host, url, version, headers, body,
                   transport: Optional[Transport] = None,
                   sni: Optional[str] = None) -> "Request":
    return Request(method=method, url=url, headers=headers, body=body, host=host,
                   version=version, scheme=scheme, sni=sni, transport=transport)
