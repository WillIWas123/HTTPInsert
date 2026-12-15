"""Requests transport with exclusive session leases and local wire settings.

Header name fuzzing and HTTP version overrides belong to these connections;
importing HTTPInsert never changes requests or http.client process globals.
"""
from contextlib import contextmanager
from functools import lru_cache
import http.client
import queue

import requests
import urllib3
from requests.adapters import HTTPAdapter
from .base import Response, Transport
urllib3.disable_warnings()


class _WireHeaders:
    def putheader(self, header, *values):
        if self._HTTPConnection__state != http.client._CS_REQ_STARTED:
            raise http.client.CannotSendHeader()
        name = header.encode("ascii") if isinstance(header, str) else header
        encoded = []
        for value in values:
            value = str(value).encode("latin-1") if not isinstance(value, bytes) else value
            if http.client._is_illegal_header_value(value):
                raise ValueError("Invalid header value %r" % (value,))
            encoded.append(value)
        self._output(name + b": " + b"\r\n\t".join(encoded))


@lru_cache(maxsize=32)
def _pool_classes(version):
    if version.startswith("HTTP/2") or version.startswith("HTTP/3"):
        raise ValueError("RequestsTransport supports HTTP/1.x; use a compatible transport for HTTP/2 or HTTP/3")
    if "\r" in version or "\n" in version:
        raise ValueError("HTTP version cannot contain line breaks")
    attrs = {"_http_vsn_str": version, "_http_vsn": 10 if version == "HTTP/1.0" else 11}
    http = type("WireHTTPConnection", (_WireHeaders, urllib3.connection.HTTPConnection), attrs)
    https = type("WireHTTPSConnection", (_WireHeaders, urllib3.connection.HTTPSConnection), attrs)
    return {
        "http": type("WireHTTPPool", (urllib3.HTTPConnectionPool,), {"ConnectionCls": http}),
        "https": type("WireHTTPSPool", (urllib3.HTTPSConnectionPool,), {"ConnectionCls": https}),
    }


class SNIAdapter(HTTPAdapter):
    """Adapter whose pools own the HTTP version and TLS server-name settings."""
    def __init__(self, server_hostname=None, version="HTTP/1.1", **kwargs):
        self._version = version
        self._server_hostname = server_hostname
        self._wire_pools = _pool_classes(version)
        super().__init__(**kwargs)

    def init_poolmanager(self, connections, maxsize, block=False, **kwargs):
        if self._server_hostname:
            kwargs["server_hostname"] = self._server_hostname
        super().init_poolmanager(connections, maxsize, block=block, **kwargs)
        self.poolmanager.pool_classes_by_scheme = self._wire_pools.copy()

    def proxy_manager_for(self, proxy, **kwargs):
        if self._server_hostname:
            kwargs["server_hostname"] = self._server_hostname
        manager = super().proxy_manager_for(proxy, **kwargs)
        if proxy.lower().startswith("socks"):
            if not getattr(manager, "_httpinsert_configured", False):
                pools = {}
                for scheme, pool in manager.pool_classes_by_scheme.items():
                    conn = type("WireSOCKSConnection", (_WireHeaders, pool.ConnectionCls),
                                {"_http_vsn_str": self._version,
                                 "_http_vsn": 10 if self._version == "HTTP/1.0" else 11})
                    pools[scheme] = type("WireSOCKSPool", (pool,), {"ConnectionCls": conn})
                manager.pool_classes_by_scheme = pools
                manager._httpinsert_configured = True
        else:
            manager.pool_classes_by_scheme = self._wire_pools.copy()
        return manager


class RequestsTransport(Transport):
    def __init__(self, pool_size=1, verify=False, allow_redirects=False):
        if pool_size < 1:
            raise ValueError("pool_size must be positive")
        self.verify = verify
        self.allow_redirects = allow_redirects
        self._sessions = [requests.Session() for _ in range(pool_size)]
        self._available = queue.Queue()
        for session in self._sessions:
            self._available.put(session)

    @contextmanager
    def _session(self, sni=None, version="HTTP/1.1"):
        # A lease extends through redirects and full response-body consumption.
        session = self._available.get()
        try:
            config = (sni, version)
            if getattr(session, "_httpinsert_config", None) != config:
                adapters = {"http://": SNIAdapter(version=version),
                            "https://": SNIAdapter(server_hostname=sni, version=version)}
                for prefix, adapter in adapters.items():
                    previous = session.adapters.get(prefix)
                    session.mount(prefix, adapter)
                    if previous is not None:
                        previous.close()
                session._httpinsert_config = config
            yield session
        finally:
            self._available.put(session)

    @staticmethod
    def prepare(request):
        if request.raw_transfer_encoded:
            raise ValueError("Raw transfer-encoded bodies require a wire transport; RequestsTransport would reframe them")
        prepped = requests.Request(method=request.method, url=request.url, data=request.body).prepare()
        prepped.method = request.method
        prepped.url = request.url
        headers = request.headers.copy()
        if request.framing == "auto":
            # Body is decoded entity data, not an already chunk-framed stream.
            had_framing = "Content-Length" in headers or "Transfer-Encoding" in headers
            headers.remove("Transfer-Encoding")
            if request.body is not None or had_framing:
                headers.set("Content-Length", str(len(request.body or b"")))
        prepped.headers = _to_wire_headers(headers)
        return prepped

    def send(self, request, **kwargs):
        elapsed = 0.0
        try:
            prepped = self.prepare(request)
            opts = dict(verify=self.verify, allow_redirects=self.allow_redirects)
            opts.update(kwargs)
            if opts.get("stream"):
                raise ValueError("Streaming responses would escape the session lease")
            with self._session(getattr(request, "sni", None), request.version) as session:
                def dispatch():
                    raw = session.send(prepped, **opts)
                    raw.content  # consume inside the lease and measured interval
                    return raw
                # Time actual I/O, excluding preparation and pool contention.
                raw, elapsed, error = self._timed(dispatch)
        except Exception as exc:
            return Response(elapsed_ms=elapsed, error=exc)
        if error is not None:
            return Response(elapsed_ms=elapsed, error=error)
        return Response(status=raw.status_code, headers=dict(raw.headers), body=raw.content,
                        elapsed_ms=elapsed, raw=raw)

    def close(self):
        """Close after all callers have finished using the transport."""
        for session in self._sessions:
            session.close()


def _to_wire_headers(headers):
    """Preserve duplicate lines; urllib3 groups interleaved duplicate names."""
    hd = urllib3.HTTPHeaderDict()
    for key, value in headers.items():
        hd.add(key, value)
    return hd
