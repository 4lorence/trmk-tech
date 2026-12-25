"""Ограниченный по времени поиск локальных Bambu Lab через SSDP."""
import ipaddress
import re
import socket
import threading
import time

_LOCK = threading.Lock()
_GROUP = "239.255.255.250"
_PRIVATE = tuple(ipaddress.IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def parse_packet(data, host):
    try:
        if not any(ipaddress.IPv4Address(host) in n for n in _PRIVATE):
            return None
    except ValueError:
        return None
    lines = data.decode("utf-8", errors="replace").splitlines()
    if not lines or not lines[0].upper().startswith(("NOTIFY ", "HTTP/1.1 200")):
        return None
    headers = {}
    for line in lines[1:]:
        key, sep, value = line.partition(":")
        if sep:
            headers[key.strip().lower()] = value.strip()
    if "urn:bambulab-com:device:3dprinter:1" not in (headers.get("nt", "") + " " + headers.get("st", "")).lower():
        return None
    serial = headers.get("usn", "").split("::")[0].removeprefix("uuid:").strip().upper()
    if not re.fullmatch(r"[A-Z0-9-]{1,64}", serial):
        serial = ""
    return {"host": host, "serial": serial,
            "name": (headers.get("devname.bambu.com") or headers.get("devname", ""))[:100] or "Bambu Lab " + host,
            "model": headers.get("devmodel.bambu.com", "")[:60] or "Bambu Lab"}


def discover_printers():
    if not _LOCK.acquire(blocking=False):
        raise OSError("Discovery already running")
    try:
        return _discover()
    finally:
        _LOCK.release()


def _discover():
    found = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("", 2021))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                        socket.inet_aton(_GROUP) + socket.inet_aton("0.0.0.0"))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        request = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
                   'MAN: "ssdp:discover"\r\nMX: 2\r\n'
                   "ST: urn:bambulab-com:device:3dprinter:1\r\n\r\n")
        sock.sendto(request.encode("ascii"), (_GROUP, 1900))
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            sock.settimeout(max(0.01, deadline - time.monotonic()))
            try:
                data, peer = sock.recvfrom(8192)
            except socket.timeout:
                break
            printer = parse_packet(data, peer[0])
            if printer:
                found[peer[0]] = printer
    return sorted(found.values(), key=lambda p: p["host"])
