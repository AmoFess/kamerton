#!/usr/bin/env python3
"""Kamerton / мост уведомлений: POST /play с аудиофайлом (raw body) -> paplay.

Опциональный ducking: приглушить ВСЕ играющие потоки на время уведомления.
  POST /play?duck=50  -> приглушить все sink-inputs на 50%
  POST /play?duck     -> 75% по умолчанию
  POST /play          -> играть поверх, ничего не трогать
Бип запускается ПОСЛЕ приглушения, его собственный поток не глушится;
его громкость принудительно 100% (чтобы stream-restore не запомнил пониженную).
"""
import os
import re
import signal
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

PORT = 8721
MAX_BYTES = 20 * 1024 * 1024  # 20 МБ
DUCK_DEFAULT = 75

# Внутри контейнера PulseAudio доступен через локальный unix-сокет
ENV = dict(os.environ, XDG_RUNTIME_DIR="/tmp/pulse-runtime")

EXT = {
    "audio/mpeg": "mp3", "audio/mp3": "mp3",
    "audio/wav": "wav", "audio/x-wav": "wav",
    "audio/ogg": "ogg", "audio/opus": "opus",
    "audio/flac": "flac",
}
_DEFAULT_MIME = "application/octet-stream"

_duck_lock = threading.Lock()


def _list_sink_inputs():
    """[(id, volume_percent)] всех sink-inputs, кроме paplay."""
    out = subprocess.run(["pactl", "list", "sink-inputs"], env=ENV,
                         capture_output=True, text=True).stdout
    result = []
    cur_id = None
    current_is_paplay = False
    for line in out.splitlines():
        m = re.match(r"Sink Input #(\d+)", line.strip())
        if m:
            cur_id = int(m.group(1))
            current_is_paplay = False
        elif cur_id is not None and line.strip().startswith("application.name"):
            m2 = re.search(r'application\.name\s*=\s*"([^"]+)"', line)
            current_is_paplay = bool(m2 and m2.group(1) == "paplay")
        elif cur_id is not None and line.strip().startswith("Volume:"):
            m2 = re.search(r"(\d+(?:\.\d+)?)%", line)
            if m2 and not current_is_paplay:
                result.append((cur_id, float(m2.group(1))))
                cur_id = None
    return result


def _set_input_volume(sid: int, percent: float):
    subprocess.run(["pactl", "set-sink-input-volume", str(sid), f"{int(round(percent))}%"],
                   env=ENV, capture_output=True)


def _restore_inputs(saved):
    for sid, v in saved:
        _set_input_volume(sid, v)


def _force_paplay_volume(proc: subprocess.Popen):
    """Громкость потока paplay — принудительно 100%."""
    try:
        for _ in range(40):
            raw = subprocess.run(["pactl", "list", "sink-inputs"], env=ENV,
                                 capture_output=True, text=True).stdout
            for block in raw.split("\n\n"):
                if f'application.process.id = "{proc.pid}"' in block:
                    m = re.search(r"Sink Input #(\d+)", block)
                    if m:
                        _set_input_volume(int(m.group(1)), 100.0)
                    return
            time.sleep(0.05)
    except Exception:
        pass


def _parse_query(qs: str) -> dict:
    """parse_qs отбрасывает параметры без '=' — парсим вручную."""
    d = {}
    for item in qs.split("&"):
        if not item:
            continue
        k, _, v = item.partition("=")
        d[k] = v
    return d


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/play":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", 0) or 0)
        if not 0 < length <= MAX_BYTES:
            self.send_error(413, "bad length")
            return
        body = self.rfile.read(length)
        ext = EXT.get(self.headers.get("Content-Type", "").lower().split(";")[0], "bin")
        path = f"/tmp/notify-sound.{ext}"
        with open(path, "wb") as f:
            f.write(body)

        q = _parse_query(parsed.query)
        duck = None
        if "duck" in q:
            duck = DUCK_DEFAULT if q["duck"] == "" else int(q["duck"])

        p = subprocess.Popen(["paplay", path], env=ENV,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if duck is not None:
            with _duck_lock:
                saved = _list_sink_inputs()
                if saved:
                    for sid, v in saved:
                        _set_input_volume(sid, v * (100 - duck) / 100)
                    threading.Thread(target=_restore, args=(p, saved), daemon=True).start()
        threading.Thread(target=_force_paplay_volume, args=(p,), daemon=True).start()

        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):
        pass


def _restore(proc, saved):
    try:
        proc.wait(timeout=60)
    except Exception:
        proc.kill()
    finally:
        _restore_inputs(saved)


if __name__ == "__main__":
    signal.signal(signal.SIGCHLD, signal.SIG_IGN)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
