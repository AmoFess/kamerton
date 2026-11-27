#!/usr/bin/env python3
"""Kamerton / веб-микшер :8722.

Страница: master-громкость колонки + слайдеры живых потоков.
Без авторизации (домашняя LAN), без памяти: нет клиента — нет слайдера.
Громкости потоков помнит PulseAudio (module-stream-restore).
"""
import json
import os
import re
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8722
ENV = dict(os.environ, XDG_RUNTIME_DIR="/tmp/pulse-runtime")
_lock = threading.Lock()

# Логотип: руна Альгиз (SVG path — рисуется векторно, без бинарника)
RUNE_SVG = ('<svg class="rune" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">'
            '<path d="M12 2 L12 22 M12 2 L20 9 M12 2 L4 9" stroke="var(--amber)" '
            'stroke-width="2.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>')

# PNG-версия (services/rune.png) отдаётся по /rune.png
RUNE_PNG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rune.png")

PAGE = """<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kamerton</title>
<style>
:root { --bg:#241A38; --amber:#E8A33D; --text:#F2D29B; --dim:#8a7a9e; }
html,body { background:var(--bg); color:var(--text); font:16px/1.4 system-ui,sans-serif; margin:0; padding:0; }
body { max-width:1080px; margin:0 auto; padding:24px; }
h1 { font-size:1.6rem; margin:0 0 4px; display:flex; align-items:center; gap:12px; }
h1 img.rune-img { width:68px; height:68px; }
h1 .rune { color:var(--amber); font-size:1.7rem; }
.sub { color:var(--dim); font-size:.85rem; margin-bottom:24px; }
.layout { display:flex; gap:24px; align-items:flex-start; }
.mixers { flex:1.6; display:flex; flex-direction:column; align-items:center; }
.mixers > .master, .mixers > .stream, .mixers > .empty { width:100%; max-width:480px; }
.cheats { flex:1; background:#2e2247; border-radius:14px; padding:18px 20px;
          border:1px solid #3d2f58; font-size:.9rem; min-width:300px; }
.cheats h2 { font-size:1rem; margin:0 0 12px; color:var(--amber); }
.cheats table { width:100%; border-collapse:collapse; }
.cheats td { padding:5px 4px; border-bottom:1px solid #3a2c55; vertical-align:top; }
.cheats td.p { color:var(--amber); font-weight:600; white-space:nowrap; padding-right:14px; }
.cheats .note { color:var(--dim); font-size:.8rem; margin-top:12px; }
@media (max-width:800px){ .layout { flex-direction:column; } .cheats { width:100%; } }
.preset { display:flex; flex-wrap:wrap; gap:5px; margin-top:9px; justify-content:center; }
.preset button { background:#241A38; border:1px solid #4a3a66; color:var(--dim);
        border-radius:7px; padding:2px 8px; cursor:pointer; font-size:.75rem; }
.preset button:hover { color:var(--amber); border-color:var(--amber); }
.master { background:#2e2247; border-radius:14px; padding:18px; margin-bottom:20px;
          border:1px solid #3d2f58; }
.master .name { font-weight:600; margin-bottom:10px; display:flex; justify-content:space-between;}
.master .name .val { color:var(--amber); }
.stream { background:#2e2247; border-radius:14px; padding:14px 18px; margin-bottom:12px;
          border:1px solid #3d2f58; }
.stream .name { display:flex; justify-content:space-between; margin-bottom:8px; font-size:.95rem; }
.stream .name .val { color:var(--amber); }
input[type=range] { width:100%; accent-color: var(--amber); height:28px; }
.mute { background:none; border:1px solid #4a3a66; color:var(--dim); border-radius:8px;
        padding:2px 10px; cursor:pointer; font-size:.8rem; }
.mute.on { color:var(--amber); border-color:var(--amber); }
.empty { color:var(--dim); text-align:center; padding:30px 0; font-style:italic; }
.err { color:#e06c75; text-align:center; padding:20px 0; }
</style></head><body>
<h1><img class="rune-img" src="/rune.png" alt="ᛉ"> Камертон</h1>
<div class="sub">сетевой звуковой движок</div>
<div class="layout">
<div class="mixers" id="root"><div class="empty">загрузка&hellip;</div></div>
<div class="cheats">
  <h2>Порты</h2>
  <table>
    <tr><td class="p">4713</td><td>PulseAudio TCP — сетевой звук для клиентов</td></tr>
    <tr><td class="p">8721</td><td>notify-sound — бипы: <code>POST /play</code> (?duck=75)</td></tr>
    <tr><td class="p">8722</td><td>этот микшер + JSON API (/api/state, /api/master)</td></tr>
  </table>
  <div class="note">MPD и клиенты: <code>PULSE_SERVER=tcp:хост:4713</code>.<br>
  Громкости потоков помнит PulseAudio. Нет клиента — нет слайдера.</div>
</div>
</div>
<script>
let muted = {};
async function refresh() {
  try {
    const r = await fetch('/api/state');
    const s = await r.json();
    muted = s.master_muted;
    render(s);
  } catch(e) {
    document.getElementById('root').innerHTML =
      '<div class="err">Kamerton не отвечает</div>';
  }
}
function render(s) {
  const root = document.getElementById('root');
  const presets = [0,10,20,30,40,50,60,70,80,90,100];
  let h = `<div class="master"><div class="name"><span>Колонка (master)</span>
    <span class="val" id="mv">${s.master_volume}%</span></div>
    <input type="range" min="0" max="130" value="${s.master_volume}"
      oninput="setMaster(this.value)" data-last="${s.master_volume}">
    <div class="preset">${presets.map(p =>
      `<button onclick="setMaster(${p}); this.closest('.master').querySelector('input').value=${p}">${p}</button>`).join('')}</div>
    <div style="text-align:right;margin-top:6px">
      <button class="mute ${s.master_muted?'on':''}" onclick="toggleMute('master', this)">
        ${s.master_muted?'включить':'выключить'}</button></div></div>`;
  if (!s.streams.length) {
    h += '<div class="empty">никто не играет</div>';
  }
  for (const st of s.streams) {
    h += `<div class="stream"><div class="name">
      <span>${esc(st.name)}</span><span class="val">${st.volume}%</span></div>
      <input type="range" min="0" max="100" value="${st.volume}"
        oninput="setStream(${st.id}, this.value)">
      <div class="preset">${presets.map(p =>
        `<button onclick="setStream(${st.id}, ${p}); this.closest('.stream').querySelector('input').value=${p}">${p}</button>`).join('')}</div>
      <div style="text-align:right;margin-top:4px">
        <button class="mute ${st.mute?'on':''}" onclick="toggleMute(${st.id}, this)">
          ${st.mute?'включить':'выключить'}</button></div></div>`;
  }
  root.innerHTML = h;
}
function esc(s){const d=document.createElement('div');d.textContent=s;return d.innerHTML;}
let masterTimer=null, streamTimers={};
function setMaster(v){
  document.getElementById('mv').textContent=v+'%';
  clearTimeout(masterTimer);
  masterTimer=setTimeout(()=>api('/api/master',{volume:+v}),250);
}
function setStream(id,v){
  clearTimeout(streamTimers[id]);
  streamTimers[id]=setTimeout(()=>api('/api/volume',{id,volume:+v}),250);
}
function toggleMute(id,btn){
  const next=!btn.classList.contains('on');
  api('/api/mute',{id,mute:next});
}
async function api(ep,body){
  try{ await fetch(ep,{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify(body)}); }catch(e){}
}
refresh();
setInterval(refresh, 2000);
// не дёргать слайдер под рукой пользователя: поллинг обновляет только список
</script></body></html>"""


def _run(*args):
    return subprocess.run(list(args), env=ENV, capture_output=True, text=True).stdout


def _state():
    with _lock:
        # master: громкость и mute дефолтного sink
        sinks = _run("pactl", "list", "sinks")
        m = re.search(r"Name:\s*(\S+)", sinks)
        sink_name = m.group(1) if m else ""
        mvol = re.search(r"Volume:.*?(\d+)%", sinks)
        master_volume = int(mvol.group(1)) if mvol else 100
        master_muted = "Mute: yes" in sinks

        # живые потоки
        raw = _run("pactl", "list", "sink-inputs")
        streams = []
        for block in raw.split("\n\n"):
            mid = re.search(r"Sink Input #(\d+)", block)
            if not mid:
                continue
            sid = int(mid.group(1))
            mname = re.search(r'application\.name\s*=\s*"([^"]*)"', block)
            mmedia = re.search(r'media\.name\s*=\s*"([^"]*)"', block)
            mvol = re.search(r"Volume:.*?(\d+)%", block)
            name = (mmedia.group(1) if mmedia and mmedia.group(1)
                    else (mname.group(1) if mname else f"stream {sid}"))
            streams.append({
                "id": sid,
                "name": name,
                "volume": int(mvol.group(1)) if mvol else 100,
                "mute": bool(re.search(r"Mute: yes", block)),
            })
        return {
            "sink": sink_name,
            "master_volume": master_volume,
            "master_muted": master_muted,
            "streams": streams,
        }


class Handler(BaseHTTPRequestHandler):
    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/index"):
            body = PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/rune.png":
            try:
                with open(RUNE_PNG, "rb") as f:
                    body = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                self.send_error(404)
        elif self.path == "/api/state":
            self._json(_state())
        elif self.path == "/api/health":
            self._json({"ok": True})
        else:
            self.send_error(404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        try:
            data = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            self.send_error(400)
            return
        with _lock:
            if self.path == "/api/master":
                vol = max(0, min(153, int(data.get("volume", 100))))
                _run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{vol}%")
                self._json({"ok": True, "volume": vol})
            elif self.path == "/api/volume":
                sid = int(data["id"])
                vol = max(0, min(100, int(data["volume"])))
                _run("pactl", "set-sink-input-volume", str(sid), f"{vol}%")
                self._json({"ok": True})
            elif self.path == "/api/mute":
                target = "@DEFAULT_SINK@" if data.get("id") == "master" else str(data["id"])
                state = "1" if data.get("mute") else "0"
                _run("pactl", "set-sink-mute", target, state)
                self._json({"ok": True})
            else:
                self.send_error(404)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
