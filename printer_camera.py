"""Bounded, on-demand camera snapshots; no background streaming."""
import ipaddress
import re
import subprocess
import threading
from urllib.parse import quote

_SLOT = threading.BoundedSemaphore(1)

class CameraError(Exception):
    pass

def capture(host, ciphertext):
    from printer_secrets import decrypt
    try:
        addr = ipaddress.IPv4Address(host)
        if not any(addr in ipaddress.IPv4Network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
            raise ValueError()
        code = decrypt(ciphertext)
        if not re.fullmatch(r"[A-Za-z0-9]{8}", code):
            raise ValueError()
    except Exception:
        raise CameraError("Проверьте настройки камеры") from None
    if not _SLOT.acquire(blocking=False):
        raise CameraError("Камера занята. Повторите позже")
    try:
        url = f"rtsps://bblp:{quote(code, safe='')}@{addr}:322/streaming/live/1"
        result = subprocess.run(
            ["ffmpeg","-nostdin","-hide_banner","-loglevel","error",
             "-rtsp_transport","tcp","-i",url,"-an","-frames:v","1",
             "-vf","scale=960:-2","-f","image2pipe","-vcodec","mjpeg","pipe:1"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=25,
        )
        if result.returncode or not result.stdout.startswith(b"\xff\xd8") or len(result.stdout)>2000000:
            raise CameraError("Не удалось получить кадр")
        return result.stdout
    except subprocess.TimeoutExpired:
        raise CameraError("Камера не ответила вовремя") from None
    except OSError:
        raise CameraError("FFmpeg недоступен") from None
    finally:
        _SLOT.release()


_PREVIEW_SLOTS = threading.BoundedSemaphore(8)

async def stream(host, ciphertext, preview=False):
    import asyncio
    from printer_secrets import decrypt
    slot = _PREVIEW_SLOTS if preview else _SLOT
    if not slot.acquire(blocking=False):
        return
    proc = None
    try:
        addr = ipaddress.IPv4Address(host)
        if not any(addr in ipaddress.IPv4Network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
            return
        code = decrypt(ciphertext)
        if not re.fullmatch(r"[A-Za-z0-9]{8}", code):
            return
        url = f"rtsps://bblp:{quote(code, safe='')}@{addr}:322/streaming/live/1"
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg","-nostdin","-hide_banner","-loglevel","error",
            "-rtsp_transport","tcp","-i",url,"-an","-vf","fps=5,scale=320:-2" if preview else "fps=5,scale=640:-2",
            "-threads","1","-c:v","mjpeg","-q:v","6","-f","mpjpeg","-boundary_tag","frame","pipe:1",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        deadline = asyncio.get_running_loop().time() + 300
        while asyncio.get_running_loop().time() < deadline:
            chunk = await asyncio.wait_for(proc.stdout.read(65536), timeout=25)
            if not chunk:
                break
            yield chunk
    except Exception:
        return
    finally:
        try:
            if proc is not None:
                if proc.returncode is None:
                    try:
                        proc.kill()
                    except ProcessLookupError:
                        pass
                await asyncio.shield(proc.communicate())
        finally:
            slot.release()
