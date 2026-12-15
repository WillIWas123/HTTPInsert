# HTTPInsert

A Python library for finding insertion points in HTTP requests and injecting payloads into any part of them — method, path, query, headers (including duplicate keys), cookies, and structured bodies (form, JSON, XML, multipart) — with a Hackvertor-style codec pipeline for encoded sections like SAML.

## Install

```
pip install httpinsert
```

Requires Python 3.9+.

## Quick start

```python
from httpinsert import raw_request, find_insertion_points

req = raw_request("https", b"""GET /search?q=hi&lang=en HTTP/1.1
Host: example.com
User-Agent: demo
""")

for ip in find_insertion_points(req, location="query", default=True):
    ins = ip.insert("payload", req, format=True)
    resp = req.send(insertions=[ins])
    print(ip, "->", resp)
```

`default=True` returns value-only insertion points, excluding key-name points and new-param slots. Drop it to get everything.

## Core concepts

| Concept | Description |
|---------|-------------|
| `Request` | Mutable holder for method, URL, headers, body, host and version. Insertions always run on a `copy()`. |
| `Location` | A strategy that finds insertion points and applies a value to one. Subclass to add your own. |
| `LocationRegistry` | An ordered set of locations. A shared `DEFAULT` is used unless you pass your own. |
| `InsertionPoint` | An addressable spot in the request (query value, duplicate header, XML attribute, whole body, etc.). |
| `Insertion` | An insertion point bound to a payload, ready to apply or send. |
| `codecs` / tags | Reversible `bytes -> bytes` transforms, composed with Hackvertor-style `<@base64><@deflate>...` tags. |
| `Transport` | Turns a `Request` into a `Response`. Default uses `requests`; swap for sockets, httpx or HTTP/2. |

## Locations

Built-in locations that can be targeted with `find_insertion_points(req, location=...)`:

- **`query`** — query string parameters
- **`path`** — URL path segments
- **`headers`** — header values and names
- **`cookies`** — cookie values
- **`body`** — form fields, JSON keys/values, XML elements/attributes, multipart fields (dispatched by Content-Type)
- **`method`** — the HTTP method
- **`sni`** — TLS Server Name Indication
- **`version`** — HTTP version string
- **`manual`** — `FUZZ` markers placed anywhere in the request

## Filtering insertion points

```python
find_insertion_points(req, location="headers")                # all header points
find_insertion_points(req, location="query", key="q")         # specific parameter
find_insertion_points(req, location="query", key_param=True)  # fuzz param names
find_insertion_points(req, location="query", new_param=True)  # add new params
find_insertion_points(req, location="body", full=True)        # replace the whole body
```

## Duplicate headers

Headers are stored as an ordered multidict — same-name headers are kept as separate entries, not folded into a comma-joined value.

```python
from httpinsert import Headers

h = Headers()
h.add("X-Forwarded-For", "10.0.0.1")
h.add("X-Forwarded-For", "10.0.0.2")

h.get_all("X-Forwarded-For")  # ['10.0.0.1', '10.0.0.2']
list(h.items())                # two separate entries
```

Each occurrence is its own insertion point (by `index`), so you can target the second `X-Forwarded-For` specifically.

## Adding new parameters

```python
from httpinsert import find_insertion_points, apply_insertions

slot = find_insertion_points(req, location="query", new_param=True)[0]
new = apply_insertions(req, [
    slot.insert(("debug", "1")),
    slot.insert(("admin", "true")),
])
# ...&debug=1&admin=true
```

Works for headers, cookies, form, JSON and XML new-param slots too.

## Structured bodies

The body location dispatches on `Content-Type`. Every field becomes a value point (and a key point for renaming); nested structures are flattened into readable paths.

```python
# JSON: {"user": {"name": "bob"}, "tags": ["x", "y"]}
# keys: user.name, tags[0], tags[1]

# XML: elements addressed by document order
# keys: Issuer[2]/text(), AuthnRequest[0]/@ID
```

## FUZZ markers

Place `FUZZ` anywhere in the request — each occurrence becomes its own insertion point.

```python
req = raw_request("https", b"GET /api/FUZZ/users?role=FUZZ HTTP/1.1\nHost: x\n\n")
pts = find_insertion_points(req, location="manual")

# Sniper: one marker per request, the rest are removed
apply_insertions(req, [pts[0].insert("value")])

# All markers at once
apply_insertions(req, [ip.insert(f"P{i}") for i, ip in enumerate(pts)])
```

Markers you don't fill are removed automatically — a payload containing `FUZZ` is never re-substituted.

## Codec tags

Hackvertor-style tags for encoding/decoding. Tags nest and evaluate inside-out; prefix with `d_` to decode.

```python
from httpinsert import format_payload

# Decode a SAMLRequest:
xml = format_payload("<@d_deflate><@d_base64>" + value + "<@/d_base64><@/d_deflate>")

# Re-encode after editing:
wire = format_payload("<@base64><@deflate>" + edited_xml + "<@/deflate><@/base64>")
```

Or attach a codec chain to an insertion point:

```python
ip = ip.with_codec(["base64", "deflate"])  # auto-wraps every payload
```

Built-in codecs: `base64`, `base64url`, `base64_nopad`, `url`, `url_plus`, `url_all`, `deflate`, `zlib`, `gzip`, `hex`, `html`, `html_all`, `upper`, `lower`.

Register custom codecs:

```python
from httpinsert import codecs
codecs.register("rot13",
    encode=lambda d: bytes((b + 13) % 256 for b in d),
    decode=lambda d: bytes((b - 13) % 256 for b in d))
```

## Multi-point fuzzing

`apply_insertions` / `send(insertions=[...])` accept multiple insertions, enabling classic attack modes:

```python
pts = find_insertion_points(req, location="manual")

# Pitchfork
for row in zip(usernames, passwords):
    req.send(insertions=[ip.insert(p) for ip, p in zip(pts, row)])

# Battering ram
for payload in wordlist:
    req.send(insertions=[ip.insert(payload) for ip in pts])

# Cluster bomb
for combo in itertools.product(usernames, passwords):
    req.send(insertions=[ip.insert(p) for ip, p in zip(pts, combo)])
```

## Custom locations

```python
from httpinsert import Location, InsertionPoint, LocationRegistry, find_insertion_points

class Dashes(Location):
    name = "dashes"
    def find(self, request):
        path = urlsplit(request.url).path
        return [InsertionPoint(self, "dashes", str(i), seg, default=False)
                for i, seg in enumerate(path.split("-"))]
    def apply(self, request, ip, value, encode=True):
        parts = urlsplit(request.url); segs = parts.path.split("-")
        segs[int(ip.key)] = quote(value) if encode else value
        request.url = urlunsplit(parts._replace(path="-".join(segs)))
        return request, request.url

reg = LocationRegistry().register(Dashes())
find_insertion_points(req, registry=reg)
```

## Pluggable transport

```python
from httpinsert import Transport, Response, set_default_transport

class MyTransport(Transport):
    def send(self, request, **kwargs) -> Response:
        ...  # raw socket, httpx, HTTP/2, etc.
        return Response(status=200, headers={}, body=b"...", elapsed_ms=12.3)

set_default_transport(MyTransport())
```

## Disclaimer

Beta software for authorised security testing only. You are responsible for how you use it.

## License

MIT
