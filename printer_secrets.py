"""Шифрование кодов доступа отдельным локальным ключом."""
import os
import threading
from pathlib import Path

_LOCK = threading.Lock()
_KEY = Path(__file__).resolve().parent / ".printer_secret"


def _cipher():
    from cryptography.fernet import Fernet
    with _LOCK:
        try:
            fd = os.open(_KEY, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as stream:
                stream.write(Fernet.generate_key())
                stream.flush()
                os.fsync(stream.fileno())
        return Fernet(_KEY.read_bytes())


def encrypt(code):
    return _cipher().encrypt(code.encode("utf-8")).decode("ascii")


def decrypt(ciphertext):
    return _cipher().decrypt(ciphertext.encode("ascii")).decode("utf-8")
