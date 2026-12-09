# muro-http

[muro-http](https://github.com/murolang/muro-http) is an HTTP/1.1 and HTTP/2
library written in [muro](https://github.com/murolang/muro). The books
(checked state machines) decide request framing, admission, keep-alive, HPACK
and HTTP/2 flow control; a C host owns the sockets and calls one handler per
request.

The handler is the library's `examples/arena/arena.c`, built against muro-http
at the commit pinned by `MURO_HTTP_REF` in the Dockerfile. The generated C is
committed in that repository, so the image needs a C compiler and OpenSSL, not
the muro compiler.

| Port | Protocol |
| --- | --- |
| 8080 | HTTP/1.1, gzip on |
| 8081 | HTTP/1.1 over TLS (ALPN `http/1.1`), gzip off |
| 8082 | HTTP/2 cleartext with prior knowledge, gzip on |
| 8443 | HTTP/2 over TLS (ALPN `h2`, falls back to `http/1.1`), gzip on |

What the entry does:

- Every listener runs one worker process per CPU in the container's affinity
  mask (`MURO_HTTP_WORKERS` or `--workers` override). The library's default is
  one process, which is why the entry declares `"mode": "tuned"`.
- `/baseline11`, `/baseline2`, `/pipeline`, `/echo`, `/spec` and `/spec/headers`
  are matched by hand in the handler, and query values are read from the raw
  query slice, so the entry declares no routing, no middleware and no request
  helpers in `completeness`.
- `/json/{count}` is answered by the library's JSON example module and gzipped
  with libdeflate (level 1, bodies of 256 bytes and up).
- `/static/*` is served by the library's own static handler: files and their
  `.br` and `.gz` siblings are cached in the process, the cache follows the
  directory (inotify, with a stat on lookup otherwise), and a replaced file
  changes the next response.

Not implemented by muro-http today: HTTP/3, gRPC, WebSocket on the HTTP port in
this entry, a Postgres client. The entry does not subscribe to the profiles
that need them.
