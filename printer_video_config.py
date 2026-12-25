"""Generate local go2rtc configuration without modifying the database."""
import ipaddress
import json
import os
import re
import sqlite3
import tempfile
from pathlib import Path
from urllib.parse import quote

from config import DB_NAME
from printer_secrets import decrypt


def main():
    target = Path("/run/printer-video/go2rtc.json")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    streams = {}
    db = sqlite3.connect(Path(DB_NAME).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        for pid, host, cipher in db.execute(
            "SELECT id,host,access_cipher FROM farm_printers WHERE enabled=1 AND access_cipher != ''"
        ):
            try:
                addr = ipaddress.IPv4Address(host)
                if not any(addr in ipaddress.IPv4Network(n) for n in
                           ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
                    raise ValueError()
                code = decrypt(cipher)
                if not re.fullmatch(r"[A-Za-z0-9]{8}", code):
                    raise ValueError()
                streams[f"printer_{pid}"] = (
                    f"rtsps://bblp:{quote(code, safe='')}@{addr}:322/streaming/live/1"
                )
            except Exception:
                print(f"Printer {pid}: configuration unavailable")
    finally:
        db.close()
    config = {
        "api": {"listen": "127.0.0.1:1984"},
        "rtsp": {"listen": "127.0.0.1:8554"},
        "webrtc": {"listen": ""},
        "streams": streams,
    }
    fd, temp = tempfile.mkstemp(dir=target.parent)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(config, f)
        os.replace(temp, target)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    print("Configured streams:", ", ".join(streams) or "none")


if __name__ == "__main__":
    main()
