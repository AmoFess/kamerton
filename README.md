# Kamerton — сетевой звуковой движок

Единый владелец звука в доме: docker-контейнер, к которому обращаются все клиенты.
Философия — «автомат Калашникова»: просто, надёжно, без умностей.

## Состав

```
kamerton (docker)
├── PulseAudio    :4713  микшер + TCP для клиентов (native pulse-протокол)
├── notify-sound  :8721  бипы/уведомления + ducking  (POST /play)
├── audio-mixer   :8722  веб-страница громкостей (master + живые потоки)
└── volume-guard         сторож громкости (внутри контейнера, каждые 5 мин)
```

Правила:
1. Хост НЕ играет звук сам. Все клиенты ходят в Kamerton.
2. Каждый клиент управляет только своей громкостью потока.
3. Всё микшируется одновременно. Никаких автопауз — паузит только человек.
4. Громкости потоков помнит PulseAudio (module-stream-restore).
5. Приложение не играет → его слайдера на странице нет. Появилось → появился.

## Установка на новой машине

```bash
git clone <repo> && cd kamerton
# 1. Узнать звуковушку:
ls /dev/snd/by-id/
# 2. Поправить AUDIO_DEVICE в docker-compose.yml (если отличается)
# 3. Запустить:
docker compose up -d
```

Клиенты (MPD, скрипты, ТГ-бот) настраиваются на `PULSE_SERVER=tcp:<хост>:4713`
и `http://<хост>:8721/play` для бипов — адреса не зависят от машины.

## API

### notify-sound (:8721)
- `POST /play` — тело = raw аудиофайл (wav/mp3/ogg/flac), Content-Type задаёт формат
- `?duck=50` — приглушить остальные потоки на 50% на время звука
- `?duck` (без значения) — 75% по умолчанию; без параметра — играть поверх

### audio-mixer (:8722)
- `GET /` — веб-страница (тёмная, «янтарная ночь»)
- `GET /api/state` — JSON: master + все живые потоки
- `POST /api/volume` — `{"id": <sink-input-id>, "volume": 65}`
- `POST /api/master` — `{"volume": 80}`
- `POST /api/mute` — `{"id": <id>, "mute": true|false}` (id="master" — mute колонки)

## Файлы

| Файл | Назначение |
|------|-----------|
| docker-compose.yml | сервис + проброс USB и портов |
| pulse/default.pa | конфиг PulseAudio (TCP, default sink) |
| pulse/client.conf | daemon-настройки |
| services/notify_sound.py | мост уведомлений + ducking |
| services/audio_mixer.py | веб-микшер |
| services/volume_guard.py | сторож громкости |
