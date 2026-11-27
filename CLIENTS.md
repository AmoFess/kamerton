# Kamerton — документация для разработчиков клиентов

Как подключить любую программу к сетевому звуку Kamerton.
Без воды: протоколы, порты, примеры. `<host>` — адрес машины с Kamerton.

## Общее

Kamerton — docker-контейнер, единственный владелец звуковой колонки.
Три точки входа, все открытые, без авторизации (доверенная LAN):

| Порт | Протокол | Для чего |
|------|----------|----------|
| 4713 | PulseAudio native over TCP | музыка/любой звук (проигрыватели) |
| 8721 | HTTP | короткие уведомления-бипы |
| 8722 | HTTP + JSON | веб-микшер и API громкостей |

Правило: клиент управляет только **своей** громкостью потока. Общая громкость
колонки (master) — не его дело. Всё одновременно играющее микшируется.

---

## 1. Музыка / любой звук → порт 4713

Стандартный **PulseAudio native-протокол поверх TCP**. Никакого своего API —
подходит любая библиотека/программа, умеющая PulseAudio.

### Способ А. Программа уже умеет PulseAudio

Задать переменную окружения перед запуском:

```bash
PULSE_SERVER=tcp:<host>:4713 <программа>
```

Работает для: mpv, VLC, paplay, pactl, piper (TTS), sox, и т.д.
Без установки чего-либо в системе.

### Способ Б. MPD (music player daemon)

В `/etc/mpd.conf`:

```
audio_output {
    type       "pulse"
    name       "Kamerton"
    server     "<host>:4713"
    mixer_type "software"
}
```

### Способ В. Своё приложение (кодинг-агенту)

- **Linux:** библиотека `libpulse` (пакет `pulseaudio` / `libpulse-dev`).
  Подключение: `pa_context_connect(pa, "tcp:<host>:4713", ...)`.
  Воспроизведение: `pa_stream` → `pa_stream_write`.
- **Python:** `pulsectl` (`pip install pulsectl`):

```python
import pulsectl
with pulsectl.Pulse("my-player", server="tcp:<host>:4713") as p:
    # источник: файл/декодер на ваш выбор, дальше PCM
    ...
```

- **Windows/macOS:** качать PCM в TCP-сокет нельзя — нативный протокол не для
  этого. Для Windows-проигрывателей (AIMP, WinAmp-подобных) простейший путь —
  HTTP-мост: поднять рядом крошечный прокси, который принимает WAV/MP3 по HTTP
  и играет через локальный PulseAudio (`PULSE_SERVER=...`), либо использовать
  способ Г (ниже).

### Громкость своего потока

Клиент не обязан ничего хранить — PulseAudio помнит громкость по имени
приложения (application.name). Но можно управлять и из кода (pulsectl):

```python
p.sink_input_list()          # ваши потоки
p.sink_input_set_volume(si, pulsectl.PulseVolumeInfo(0.65))
```

Имя приложения задаётся свойством `application.name` при создании потока —
под ним вы появится в веб-микшере.

---

## 2. Уведомления / бипы → порт 8721

Один метод:

```
POST http://<host>:8721/play[?duck=N]
Content-Type: audio/mpeg | audio/wav | audio/ogg | audio/flac
Тело: аудиофайл целиком (raw bytes), лимит 20 МБ
```

- `?duck=50` — пока играет бип, остальные потоки приглушаются на 50%.
  Голый `?duck` = 75. Без параметра — играть поверх, ничего не трогать.
- Ответ `200` с телом `ok`.

Примеры:

```bash
curl -X POST --data-binary @beep.mp3 -H 'Content-Type: audio/mpeg' \
  'http://<host>:8721/play?duck=75'
```

```python
import urllib.request
def beep(path, mime="audio/mpeg", duck=75):
    data = open(path, "rb").read()
    url = "http://<host>:8721/play" + (f"?duck={duck}" if duck is not None else "")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": mime})
    return urllib.request.urlopen(req, timeout=10).status == 200
```

Предназначено для коротких сигналов (звонок, оповещение), не для музыки.

---

## 3. API громкостей → порт 8722 (JSON)

Используется веб-микшером; можно для своих пультов/скриптов.

| Метод | Тело | Действие |
|-------|------|----------|
| `GET /api/state` | — | master + все живые потоки |
| `POST /api/master` | `{"volume": 80}` | общая громкость колонки (0–153; >100 = усиление) |
| `POST /api/volume` | `{"id": 3, "volume": 65}` | громкость одного потока |
| `POST /api/mute` | `{"id": "master", "mute": true}` | мьют master или потока по id |
| `GET /api/health` | — | `{"ok": true}` |

`GET /api/state` →

```json
{
  "sink": "kamerton_out",
  "master_volume": 100,
  "master_muted": false,
  "streams": [
    {"id": 0, "name": "Music Player Daemon", "volume": 90, "mute": false}
  ]
}
```

Семантика потоков: **только живые**. Клиент замолчал → исчез из `streams`;
запел → появился. Имена берутся из `application.name` клиента.

---

## Чек-лист для кодинг-агента (пример: аудиопроигрыватель)

1. Декодируешь файл в PCM (или берёшь библиотеку с плеером: mpv, GStreamer, SDL).
2. Плееру указываешь вывод в PulseAudio: env `PULSE_SERVER=tcp:<host>:4713`
   или параметр подключения `tcp:<host>:4713`.
3. Выставляешь `application.name` — чтобы поток было видно в микшере.
4. Громкость трека — своей громкостью потока (см. API :8722 или pulsectl),
   master не трогаешь.
5. Никаких других портов/протоколов в Kamerton нет и не нужно.
