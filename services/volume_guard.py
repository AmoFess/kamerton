#!/usr/bin/env python3
"""Kamerton / сторож громкости.

Один проход (запускается entrypoint'ом каждые 300 сек):
1. Громкость потока MPD (application.name = "Music Player Daemon") — в 100%,
   если просела ниже 95% (артефакты ducking).
2. Громкость paplay-потоков — всегда 100%.
Основная громкость (MPD setvol, master) — не трогается: это зоны человека.
"""
import os
import re
import subprocess

ENV = dict(os.environ, XDG_RUNTIME_DIR="/tmp/pulse-runtime")


def main():
    out = subprocess.run(["pactl", "list", "sink-inputs"], env=ENV,
                         capture_output=True, text=True).stdout
    for block in out.split("\n\n"):
        mid = re.search(r"Sink Input #(\d+)", block)
        if not mid:
            continue
        sid = mid.group(1)
        mname = re.search(r'application\.name\s*=\s*"([^"]*)"', block)
        mvol = re.search(r"Volume:.*?(\d+)%", block)
        if not mvol:
            continue
        vol = int(mvol.group(1))
        name = mname.group(1) if mname else ""
        if name == "paplay" and vol < 100:
            subprocess.run(["pactl", "set-sink-input-volume", sid, "100%"], env=ENV)
            print(f"[guard] paplay input {sid}: {vol}% -> 100%")
        elif name == "Music Player Daemon" and vol < 95:
            subprocess.run(["pactl", "set-sink-input-volume", sid, "100%"], env=ENV)
            print(f"[guard] MPD input {sid}: {vol}% -> 100%")


if __name__ == "__main__":
    main()
