# Kamerton — сетевой звуковой движок

ᛉ Единый владелец звука в доме: docker-контейнер, к которому обращаются все клиенты.
Философия — «автомат Калашникова»: просто, надёжно, без умностей. Всё микшируется
одновременно, паузит только человек.

## Веб-интерфейс

**Микшер громкостей: порт 8722** — `http://<адрес-сервера>:8722`

Тёмная страница «янтарная ночь»: главная крутилка (master, громкость колонки) +
слайдеры всех живых потоков. Нет приложения — нет слайдера; появилось — появился.
Обновляется сам раз в 2 секунды. Без авторизации (домашняя сеть).

## Порты

| Порт | Сервис | Назначение |
|------|--------|-----------|
| **4713** | PulseAudio TCP | сетевой звук для клиентов (native pulse-протокол) |
| **8721** | notify-sound | уведомления/бипы: `POST /play` |
| **8722** | audio-mixer | **веб-интерфейс** громкостей + JSON API |

## Состав

```
kamerton (docker)
├── PulseAudio    :4713  микшер + TCP для клиентов; громкости потоков помнит сам
├── notify-sound  :8721  бипы/уведомления + ducking
├── audio-mixer   :8722  веб-страница громкостей (master + живые потоки)
└── volume-guard         сторож громкости (каждые 5 мин: paplay=100%, MPD=100%)
```

Правила («устав»):
1. Хост НЕ играет звук сам — все клиенты ходят в Kamerton.
2. Каждый клиент управляет только своей громкостью потока.
3. Всё микшируется одновременно. Никаких автопауз и приоритетов.
4. Громкости потоков помнит PulseAudio (module-stream-restore).
5. Приложение не играет → его слайдера нет. Появилось → появился.

## Установка на новой машине

```bash
git clone <repo> && cd kamerton
# 1. Узнать звуковушку:
ls /dev/snd/by-id/
# 2. Поправить пути devices: в docker-compose.yml и AUDIO_DEVICE (обычно hw:1,0 —
#    номер карты может отличаться, смотреть aplay -l)
# 3. Запустить:
docker compose up -d
```

Требования: docker + docker compose; USB-звуковушка, проброшенная в контейнер.

## Настройка клиентов

### MPD (или любой pulse-клиент по сети)

```
audio_output {
    type       "pulse"
    name       "Kamerton"
    server     "<адрес-сервера>:4713"
    mixer_type "software"
}
```

### Переменная окружения (pactl, paplay, piper и т.д.)

```bash
PULSE_SERVER=tcp:<адрес-сервера>:4713 paplay sound.wav
```

### Бипы/уведомления (notify-sound)

```bash
curl -X POST --data-binary @beep.mp3 -H 'Content-Type: audio/mpeg' \
  http://<адрес-сервера>:8721/play?duck=75
```

- тело запроса = raw аудиофайл (wav/mp3/ogg/flac), Content-Type задаёт формат
- `?duck=50` — приглушить остальные потоки на 50% на время звука
- `?duck` (без значения) — 75% по умолчанию
- без параметра — играть поверх, ничего не трогать

Клиент на Python (stdlib):

```python
import urllib.request
def play_notification(sound_file, mime="audio/mpeg", duck=75):
    data = open(sound_file, "rb").read()
    url = "http://<адрес-сервера>:8721/play" + ("" if duck is None else f"?duck={duck}")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": mime})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status == 200
```

## JSON API (audio-mixer :8722)

- `GET /api/state` — master + все живые потоки:
  `{"sink","master_volume","master_muted","streams":[{id,name,volume,mute}]}`
- `POST /api/volume` — `{"id": <sink-input-id>, "volume": 65}` (0–100)
- `POST /api/master` — `{"volume": 80}` (0–153, >100 = усиление)
- `POST /api/mute` — `{"id": <id|"master">, "mute": true|false}`
- `GET /api/health` — `{"ok": true}`

## Файлы

| Файл | Назначение |
|------|-----------|
| docker-compose.yml | сервис, проброс USB и портов |
| Dockerfile | debian-slim + pulseaudio + python3 |
| entrypoint.sh | подстановка аудиоустройства, запуск всего |
| pulse/default.pa | конфиг PulseAudio (TCP+unix, sink, stream-restore) |
| pulse/daemon.conf | daemon-настройки (без RT, логи в stderr) |
| services/notify_sound.py | мост уведомлений + ducking |
| services/audio_mixer.py | веб-микшер (:8722) |
| services/volume_guard.py | сторож громкости |
| CLIENTS.md | **документация для разработчиков клиентов** (подключение проигрывателей, бипов, API) |

## Диагностика

```bash
docker logs kamerton                    # логи всего (PA пишет в stderr)
docker exec kamerton pactl info         # XDG_RUNTIME_DIR прописан в entrypoint
docker exec kamerton pactl list sink-inputs short
```

Звук пропал: 1) `docker ps` — жив ли контейнер; 2) `docker logs kamerton | grep -i error`;
3) на хосте не должно быть pipewire/pulseaudio (устройство занято); 4) `curl :8722/api/state` —
виден ли поток клиента.

## Перенос

Контейнер stateless: конфиги в git, громкости живут в PulseAudio.
Переезд = clone → поправить devices → `docker compose up -d`.

## Поддержать автора

Если Kamerton оказался полезным — можно угостить автора кофе:

➡️ [https://tbank.ru/cf/2yqASL2n1Kc](https://tbank.ru/cf/2yqASL2n1Kc)
