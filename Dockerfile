FROM debian:bookworm-slim

# Только необходимое: pulseaudio (без X/bluetooth-костей), python3 stdlib
RUN apt-get update && apt-get install -y --no-install-recommends \
        pulseaudio \
        alsa-utils \
        python3 \
    && rm -rf /var/lib/apt/lists/*

COPY pulse/ /etc/pulse/
COPY services/ /opt/kamerton/

# default.pa — шаблон: AUDIO_DEVICE подставляется entrypoint'ом
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

# Запуск не от root: pulseaudio отказывается работать от root без --system
RUN useradd -m -u 1000 kamerton && usermod -aG audio kamerton \
    && chown -R kamerton:kamerton /opt/kamerton

USER kamerton
ENV PULSE_RUNTIME_PATH=/tmp/pulse-runtime

ENTRYPOINT ["/entrypoint.sh"]
