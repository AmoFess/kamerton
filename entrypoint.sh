#!/bin/sh
# Kamerton entrypoint: подставить аудиоустройство в default.pa и запустить всё

set -e

DEVICE="${AUDIO_DEVICE:-hw:1,0}"

# Подставить устройство: /etc/pulse принадлежит root — копируем в домашний каталог
mkdir -p $HOME/pulse-cfg
cp -r /etc/pulse/. $HOME/pulse-cfg/
sed -i "s|device=udev_device_name|device=${DEVICE} sink_name=kamerton_out|" $HOME/pulse-cfg/default.pa

# PulseAudio: скрипт -F, daemon.conf кладём в ~/.config/pulse
mkdir -p $HOME/.config/pulse
cp $HOME/pulse-cfg/daemon.conf $HOME/.config/pulse/daemon.conf
pulseaudio --daemonize=no --exit-idle-time=-1 -n -F $HOME/pulse-cfg/default.pa &
PA_PID=$!

# Ждём готовности PA
for i in $(seq 1 30); do
    if pactl info >/dev/null 2>&1; then break; fi
    sleep 0.5
done
echo "[kamerton] PulseAudio ready (sink: kamerton_out, TCP :4713)"

# Сервисы Kamerton
python3 /opt/kamerton/notify_sound.py &
python3 /opt/kamerton/audio_mixer.py &
while true; do python3 /opt/kamerton/volume_guard.py; sleep 300; done &
GUARD_PID=$!

# Если PA умер — контейнер падает целиком (docker перезапустит)
wait $PA_PID
echo "[kamerton] PulseAudio died, exiting" >&2
exit 1
