"""One HTTPS request, to one operator-approved origin and path, without redirects."""

import ipaddress
import json
import os
import queue
import re
import socket
import ssl
import threading
import time
from contextlib import suppress
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlsplit

from .protocol import Failure, encode, failure, parse

KEY_REF = re.compile(r"[A-Z][A-Z0-9_]{0,47}")
HOSTNAME = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
DENY_SUFFIXES = (
    "localhost",
    "local",
    "internal",
    "home.arpa",
    "invalid",
    "test",
    "codeforces.com",
    "luogu.com.cn",
    "luogu.com",
    "oj7.cn",
    "hydro.ac",
)


def normalize(base):
    if (
        not isinstance(base, str)
        or len(base) > 300
        or not re.fullmatch(r"https://[a-zA-Z0-9.:/_~-]+", base)
    ):
        raise Failure("endpoint")
    try:
        url = urlsplit(base)
        host = (url.hostname or "").lower()
        port = url.port
    except ValueError:
        raise Failure("endpoint") from None
    if (
        len(host) > 253
        or not HOSTNAME.fullmatch(host)
        or any(host == d or host.endswith("." + d) for d in DENY_SUFFIXES)
        or url.netloc.endswith(":")
        or port == 0
        or any(s in (".", "..") for s in url.path.split("/"))
        or "//" in url.path
    ):
        raise Failure("endpoint")
    path = url.path.rstrip("/")
    if path.endswith(("/chat/completions", "/responses", "/models")):
        raise Failure("endpoint")
    port_part = "" if port in (None, 443) else f":{port}"
    return f"https://{host}{port_part}{path}"


def _key(model):
    if not isinstance(model.key_ref, str) or not KEY_REF.fullmatch(model.key_ref):
        raise Failure("endpoint")
    prefix = f"CB_AI_{model.key_ref}"
    expected = os.environ.get(prefix + "_BASE_URL", "")
    if not expected or normalize(expected) != normalize(model.base_url):
        raise Failure("endpoint")
    value = os.environ.get(prefix + "_KEY", "")
    if not re.fullmatch(r"[\x21-\x7e]{8,1024}", value):
        raise Failure("auth")
    return value


def configured(model):
    try:
        _key(model)
        return True
    except Failure:
        return False


def endpoint(model):
    url = urlsplit(normalize(model.base_url))
    suffix = {"chat": "/chat/completions", "responses": "/responses"}.get(model.protocol)
    if not suffix:
        raise Failure("model")
    return url.hostname, url.port or 443, url.path + suffix


def resolve(host, port):
    """Reject a hostname if *any* answer bypasses the external-only policy."""
    candidates = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    result = []
    for family, kind, proto, _, address in candidates:
        if family not in (socket.AF_INET, socket.AF_INET6):
            raise Failure("endpoint")
        ip = ipaddress.ip_address(address[0])
        if (
            not ip.is_global
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_loopback
            or ip.is_link_local
            or "%" in address[0]
            or (
                ip.version == 6
                and (
                    ip.ipv4_mapped
                    or ip.sixtofour
                    or ip.teredo
                    or ip.is_site_local
                    or ip in ipaddress.ip_network("64:ff9b::/96")
                )
            )
        ):
            raise Failure("endpoint")
        result.append((family, kind, proto, address))
    if not result:
        raise Failure("network")
    return result


class _PinnedHTTPS(HTTPSConnection):
    """Use a checked numeric sockaddr while still authenticating the configured DNS name."""

    def __init__(self, host, port, timeout, abort):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self.abort = abort
        self.active_socket = None

    def connect(self):
        for family, kind, proto, address in resolve(self.host, self.port):
            if self.abort.is_set():
                raise Failure("cancelled")
            raw = socket.socket(family, kind, proto)
            self.active_socket = raw
            raw.settimeout(min(self.timeout, 10))
            try:
                raw.connect(address)
            except OSError:
                raw.close()
                continue
            try:
                self.sock = self._context.wrap_socket(
                    raw, server_hostname=self.host, do_handshake_on_connect=False
                )
                self.active_socket = self.sock
                self.sock.do_handshake()
                self.sock.settimeout(self.timeout)
                if self.abort.is_set():
                    raise Failure("cancelled")
                return
            finally:
                raw.close()
        raise Failure("network")

    def interrupt(self):
        sock = self.active_socket
        if sock is not None:
            with suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)


def _checked(events, key):
    """Do not emit a reflected bearer secret, including one split across SSE events."""
    pending = ""
    for item in events:
        if isinstance(item, int):
            yield item
            continue
        value = pending + item
        if key in value:
            raise Failure("blocked")
        tail = min(len(value), len(key) - 1)
        while tail and not value.endswith(key[:tail]):
            tail -= 1
        if len(value) > tail:
            yield value[: len(value) - tail]
        pending = value[len(value) - tail :]
    if pending:
        yield pending


def _http_failure(response):
    if 300 <= response.status < 400:
        return Failure("redirect")
    try:
        body = json.loads(response.read(8192).decode())
        return failure(response.status, body.get("error") if isinstance(body, dict) else None)
    except (ValueError, RecursionError, OSError, HTTPException):
        return failure(response.status)


class ProviderCall:
    """The caller retains control of timeouts and cancellation even during a stalled read.

    The I/O thread never opens a Django connection. A bounded queue propagates browser
    backpressure and each heartbeat gives the caller a chance to revalidate permissions.
    """

    def __init__(self, model, messages, *, limit=None):
        self.model = model
        self.payload = encode(model, messages, limit=limit)
        self._items = queue.Queue(maxsize=32)
        self._abort = threading.Event()
        self._conn = None

    def _offer(self, value):
        while not self._abort.is_set():
            try:
                self._items.put(value, timeout=0.1)
                return
            except queue.Full:
                continue

    def _perform(self):
        key = _key(self.model)
        if key.encode() in self.payload:
            raise Failure("blocked")
        host, port, path = endpoint(self.model)
        self._conn = _PinnedHTTPS(host, port, self.model.timeout, self._abort)
        if self._abort.is_set():
            return
        self._conn.request(
            "POST",
            path,
            body=self.payload,
            headers={
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json",
                "Accept": "text/event-stream" if self.model.stream else "application/json",
                "Accept-Encoding": "identity",
                "Connection": "close",
            },
        )
        with self._conn.getresponse() as response:
            if not 200 <= response.status < 300:
                raise _http_failure(response)
            if response.getheader("Content-Encoding", "identity").lower() != "identity":
                raise Failure("invalid")
            for item in _checked(parse(self.model, response), key):
                if self._abort.is_set():
                    break
                self._offer(item)

    def _work(self):
        end = None
        try:
            self._perform()
        except Failure as exc:
            end = exc.code
        except TimeoutError:
            end = "timeout"
        except (OSError, HTTPException):
            end = "network"
        except Exception:
            # Never propagate provider payloads or request headers into framework logging.
            end = "invalid"
        finally:
            if self._conn:
                self._conn.close()
            self._offer(Failure(end) if end else None)

    def events(self):
        deadline = time.monotonic() + self.model.timeout
        thread = threading.Thread(target=self._work, name="tutor-http", daemon=True)
        thread.start()
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise Failure("timeout")
                try:
                    value = self._items.get(timeout=min(remaining, 0.4))
                except queue.Empty:
                    yield None
                    continue
                if value is None:
                    return
                if isinstance(value, Failure):
                    raise value
                yield value
        finally:
            self._abort.set()
            if self._conn:
                self._conn.interrupt()
            thread.join(timeout=0.25)
