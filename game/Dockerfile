FROM python:3.12-slim-bookworm AS compiler
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev
WORKDIR /build
COPY rpi/*.c rpi/*.h ./
RUN cc -std=c11 -pthread -O2 main.c scheduler.c keypad_filter.c led.c buzzer.c -lm -o er-core

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /opt/reaper
COPY game/requirements.txt game/
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r game/requirements.txt
COPY web/dashboard.html web/dashboard.css web/style.css web/floor.js web/shared.js web/
COPY game/app.py game/sessions.py game/entrypoint.sh game/
COPY game/core/*.py game/core/
COPY game/adapter/*.py game/adapter/
COPY game/frontend/ game/frontend/
COPY game/config/ game/config/
COPY game/assets/references/game_concept_art.png game/assets/references/
COPY --from=compiler /build/er-core game/.runtime/er-core
USER 10001:10001
EXPOSE 8765
# Use Debian's Bash builtins to avoid importing a second Python HTTP stack
# on every probe while the Free instance is CPU-throttled.
HEALTHCHECK --interval=30s --timeout=10s --start-period=150s --retries=3 CMD ["/bin/bash", "-ec", "exec 3<>/dev/tcp/127.0.0.1/${PORT:-8765}\nprintf 'GET /healthz HTTP/1.0\\r\\nHost: 127.0.0.1\\r\\n\\r\\n' >&3\nread -r protocol status reason <&3\ntest \"$status\" = 200"]
ENTRYPOINT ["sh", "game/entrypoint.sh"]
