"""Network lock for the transcriber process.

`enable()` is the first thing the app runs. From then on any attempt by Python
code in this process to reach another computer (connect, send, look up a name,
or listen on a network interface) raises `NetworkBlocked`. Connections inside
the computer itself (loopback) still work, because some libraries use them
internally.

This is one of three layers. The others are: nothing in the app is written to
go online, and the installer can add a Windows Firewall rule that blocks the
app's own Python runtime from the internet.
"""

from __future__ import annotations

import ipaddress
import os
import socket

from . import APP_NAME

_ENABLED = False


class NetworkBlocked(ConnectionRefusedError):
    """Raised when code in this process tries to reach the network."""


def _host_is_local(host) -> bool:
    if host is None:
        return True
    if isinstance(host, (bytes, bytearray)):
        host = bytes(host).decode("ascii", "ignore")
    host = str(host).strip().strip("[]").lower()
    if host in ("", "localhost", "localhost.localdomain"):
        return True
    host = host.split("%", 1)[0]  # IPv6 zone id
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return bool(ip.is_loopback)


def _blocked(what: str) -> NetworkBlocked:
    return NetworkBlocked(f"{APP_NAME} works offline: {what} was blocked.")


def _check(sock, address, action: str) -> None:
    family = getattr(sock, "family", None)
    if family not in (socket.AF_INET, socket.AF_INET6):
        return  # local IPC such as AF_UNIX is fine
    if isinstance(address, tuple) and address:
        if not _host_is_local(address[0]):
            raise _blocked(f"{action} to {address[0]}")


def enable() -> None:
    """Block all non-loopback networking for the rest of this process."""
    global _ENABLED
    if _ENABLED:
        return

    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        os.environ.pop(key, None)
    os.environ.update({
        "NO_PROXY": "*", "no_proxy": "*",
        "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1", "DO_NOT_TRACK": "1",
    })

    cls = socket.socket
    orig_connect, orig_connect_ex = cls.connect, cls.connect_ex
    orig_sendto, orig_bind = cls.sendto, cls.bind
    orig_sendmsg = getattr(cls, "sendmsg", None)

    def connect(self, address):
        _check(self, address, "a connection")
        return orig_connect(self, address)

    def connect_ex(self, address):
        _check(self, address, "a connection")
        return orig_connect_ex(self, address)

    def sendto(self, data, *args):
        address = args[-1] if args else None
        _check(self, address, "sending data")
        return orig_sendto(self, data, *args)

    def bind(self, address):
        if isinstance(address, tuple) and address and getattr(self, "family", None) in (socket.AF_INET, socket.AF_INET6):
            host = address[0]
            if host in ("", None, "0.0.0.0", "::"):
                # "all interfaces" becomes "this computer only"
                address = ("127.0.0.1" if self.family == socket.AF_INET else "::1",) + tuple(address[1:])
            elif not _host_is_local(host):
                raise _blocked(f"listening on {host}")
        return orig_bind(self, address)

    cls.connect, cls.connect_ex, cls.sendto, cls.bind = connect, connect_ex, sendto, bind
    if orig_sendmsg is not None:
        def sendmsg(self, buffers, ancdata=(), flags=0, address=None):
            if address is not None:
                _check(self, address, "sending data")
                return orig_sendmsg(self, buffers, ancdata, flags, address)
            return orig_sendmsg(self, buffers, ancdata, flags)
        cls.sendmsg = sendmsg

    orig_getaddrinfo = socket.getaddrinfo

    def getaddrinfo(host, *args, **kwargs):
        if not _host_is_local(host):
            raise _blocked(f"looking up {host}")
        return orig_getaddrinfo(host, *args, **kwargs)

    def _name_guard(fn):
        def wrapper(host, *args, **kwargs):
            if not _host_is_local(host):
                raise _blocked(f"looking up {host}")
            return fn(host, *args, **kwargs)
        return wrapper

    socket.getaddrinfo = getaddrinfo
    socket.gethostbyname = _name_guard(socket.gethostbyname)
    socket.gethostbyname_ex = _name_guard(socket.gethostbyname_ex)
    socket.gethostbyaddr = _name_guard(socket.gethostbyaddr)
    _ENABLED = True


def is_enabled() -> bool:
    return _ENABLED


def self_test() -> dict:
    """Try to reach the internet and report whether each attempt was blocked."""
    results = {}
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(2)
        try:
            s.connect(("1.1.1.1", 443))
            results["connect"] = False
        finally:
            s.close()
    except NetworkBlocked:
        results["connect"] = True
    except OSError:
        results["connect"] = None  # failed for another reason (no network), so not proven
    try:
        socket.getaddrinfo("example.com", 443)
        results["dns"] = False
    except NetworkBlocked:
        results["dns"] = True
    except OSError:
        results["dns"] = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.sendto(b"x", ("8.8.8.8", 53))
            results["udp"] = False
        finally:
            s.close()
    except NetworkBlocked:
        results["udp"] = True
    except OSError:
        results["udp"] = None
    results["all_blocked"] = all(v is True for v in (results["connect"], results["dns"], results["udp"]))
    return results
