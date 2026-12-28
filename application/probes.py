"""Worker-only, pinned HTTPS catalog. No redirects or stored bodies."""

import ipaddress
import json
import multiprocessing
import re
import socket
import ssl
import time
from http.client import HTTPException, HTTPSConnection

MAX_BYTES = 65536
PATHS = ("/health/live", "/health/ready")


def destination(entry):
    host, address, path = entry
    ip = ipaddress.IPv4Address(address)
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if (
        not re.fullmatch(rf"(?:{label}\.)+[a-z]{{2,63}}", host)
        or len(host) > 253
        or path not in PATHS
        or not ip.is_global
        or ip.is_multicast
        or ip.is_reserved
    ):
        raise ValueError("Invalid catalog entry")
    return host, str(ip), path


def catalog(raw):
    entries = json.loads(raw or "{}")
    return {key: destination(entry) for key, entry in entries.items()}


class Pinned(HTTPSConnection):
    def __init__(self, host, address, timeout):
        super().__init__(host, 443, timeout=timeout)
        self.address = address

    def connect(self):
        answers = socket.getaddrinfo(
            self.host, 443, socket.AF_INET, socket.SOCK_STREAM
        )
        if self.address not in {answer[4][0] for answer in answers}:
            raise ValueError("Unapproved destination")
        with socket.create_connection(
            (self.address, 443), self.timeout
        ) as raw:
            if raw.getpeername()[:2] != (self.address, 443):
                raise ValueError("Unexpected peer")
            self.sock = self._context.wrap_socket(
                raw, server_hostname=self.host
            )


def request_once(client, path):
    status = None
    try:
        client.request("GET", path, headers={"Connection": "close"})
        with client.getresponse() as response:
            status = response.status
            if 300 <= status < 400:
                return "redirect", status
            if len(response.read(MAX_BYTES + 1)) > MAX_BYTES:
                return "oversize", status
            return ("ok" if 200 <= status < 300 else "http"), status
    except TimeoutError:
        return "timeout", status
    except socket.gaierror:
        return "dns", status
    except ssl.SSLError:
        return "tls", status
    except (HTTPException, OSError):
        return "connection", status
    finally:
        client.close()


def child(pipe, entry, timeout):
    try:
        host, address, path = destination(entry)
        start = time.monotonic()
        reason, status = request_once(Pinned(host, address, timeout), path)
        pipe.send(
            (reason, status, round((time.monotonic() - start) * 1000, 2))
        )
    except ValueError:
        pipe.send(None)


def probe(entry, timeout):
    # A blocked resolver and a slow drip must both respect the total budget.
    ctx = multiprocessing.get_context("spawn")
    reader, writer = ctx.Pipe(False)
    with reader, writer:
        proc = ctx.Process(target=child, args=(writer, entry, timeout))
        deadline = time.monotonic() + timeout
        proc.start()
        writer.close()
        try:
            if reader.poll(max(0, deadline - time.monotonic())):
                return reader.recv()
            return ("timeout", None, timeout * 1000)
        except EOFError:
            return None
        finally:
            if proc.is_alive():
                proc.kill()
            proc.join()
            proc.close()
