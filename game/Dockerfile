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
HEALTHCHECK --interval=15s --timeout=4s --start-period=8s --retries=3 CMD ["python","-c","from urllib.request import urlopen; urlopen('http://127.0.0.1:8765/healthz', timeout=3).close()"]
ENTRYPOINT ["sh", "game/entrypoint.sh"]
