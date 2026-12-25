# Working UI is compiled once; runtime containers serve the immutable bundle locally.
FROM node:24-alpine@sha256:0b019592717d952c939500c73f855a8441f7b6d0b9ad4b4cdcaf086c7de477c4 AS auditor-ui
WORKDIR /build
COPY apps/auditor/package.json apps/auditor/package-lock.json ./apps/auditor/
RUN cd apps/auditor && npm ci --ignore-scripts
COPY apps/auditor ./apps/auditor
COPY src/web/static ./src/web/static
RUN npm run build --prefix apps/auditor -- --base=/tg/walk/visual/app/ --outDir=dist-mini

# Образ бота выездных проверок (задача T070, блок infra).
#
# python:3.12-slim — Debian, не Alpine (решение D009 / docs/furca/plan.md,
# раздел «Стек»): musl-сборки Alpine не дают нужных системных библиотек
# Pango, на которых держится WeasyPrint.
FROM python:3.12-slim@sha256:a6e34c598f2467ed0e9a8d349809fcd8b5c603269512df273a0bb1784edc11b1

# Системные зависимости слоем отдельно от кода — код меняется на каждый
# коммит, список пакетов почти никогда.
#
#  - libpango-1.0-0, libpangoft2-1.0-0, libharfbuzz-subset0 — рендерер PDF
#    (WeasyPrint 70.x, решение D009) кладёт текст через Pango/HarfBuzz.
#  - fonts-dejavu-core — кириллица (решение D009). Отчёт подключает свою
#    копию DejaVu Sans прямым путём из `engine/assets/fonts`
#    (`engine/report.py`, `@font-face … src: url("file://…")`), поэтому сам
#    шрифт в образ уже попадает вместе с кодом; системный пакет — фолбэк для
#    Pango/fontconfig на случай глифов вне явного `@font-face`, та же гарнитура.
#  - ffmpeg — перекодировка голосовых из OGG/Opus перед распознаванием
#    (решение D008): Telegram отдаёт формат, который OpenAI API не принимает
#    напрямую.
#  - tzdata — чтобы значение переменной TZ (задаётся в compose) вообще на
#    что-то указывало: без неё контейнер живёт по UTC, и даты в отчёте
#    партнёру уезжают на сутки относительно места проверки.
#  - procps — `pgrep` для healthcheck контейнера: у бота нет HTTP-порта
#    (long polling, решение D004), проверка живости идёт по процессу.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpango-1.0-0 \
        libpangoft2-1.0-0 \
        libharfbuzz-subset0 \
        fonts-dejavu-core \
        ffmpeg \
        tzdata \
        procps \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# `src/domain/config.py` считает корень проекта как `parents[2]` от своего
# файла и ищет `engine/audit.py` рядом с `src/` — оба каталога обязаны лежать
# сиблингами прямо под WORKDIR, как в самом репозитории.
COPY pyproject.toml requirements.txt requirements-build.txt ./
COPY engine ./engine
COPY src ./src
COPY --from=auditor-ui --chown=10001:10001 /build/apps/auditor/dist-mini ./apps/auditor/dist-mini
# Сид демо-набора (`tools/seed_demo.py`, задача T074) — тоже код продукта:
# демо-стенд из `docker-compose.yml` (профиль `demo`) запускает его этим же
# образом, а не отдельным. Синтетический чек-лист рядом не копируется: он
# монтируется снаружи, как и боевая методика, — тогда правка данных в `main`
# доезжает до демо без пересборки образа (задача T102).
COPY tools ./tools
# Бланк нового чек-листа (`src/mcp/checklists.py: BLANK_DIR`) — без него
# «Новый чек-лист» в контейнере отказывает «бланк неполный» (#758).
COPY checklist-blank ./checklist-blank

# Checkout под umask 077 даёт новые исходники 0600 и каталоги 0700.
# COPY сохраняет режимы и root-владельца: штатный app иначе не прочтёт код.
# Нормализуем только скопированный код; секретов и изменяемых томов здесь нет.
# X сохраняет исполняемость скриптов, но не делает исполняемым обычный исходник.
RUN find /app/src /app/engine /app/tools /app/checklist-blank -type d -exec chmod 0755 {} + \
    && find /app/src /app/engine /app/tools /app/checklist-blank -type f -exec chmod u=rwX,go=rX {} + \
    && chmod 0644 /app/pyproject.toml /app/requirements.txt /app/requirements-build.txt

# Зависимости — из lockfile с хэшами (`requirements.txt`, всё дерево продукта,
# см. GHSA-7gm6-hc9m-w3vc): `--require-hashes` отказывает на любом пакете, чьего хэша нет в
# файле или не совпал, а транзитивные версии не плавают между сборками. Файл
# обновляется `make lock`, без экстры dev: ruff/mypy/pytest в проде не нужны и
# увеличивают образ.
RUN pip install --no-cache-dir --no-cache --require-hashes -r requirements.txt -r requirements-build.txt

# Glovo selects a restaurant by delivery coordinates in its ordinary public
# visitor session. CFT is fixed and checksum-verified, without login or a proxy.
RUN python -m playwright install-deps chromium \
    && python tools/install_chrome.py \
    && rm -rf /var/lib/apt/lists/*
ENV GLOVO_CHROME=/opt/chrome-for-testing/chrome-linux64/chrome

# Сам проект — editable, а не обычная установка: обычный `pip install .`
# копирует пакет в site-packages, и `Path(__file__).resolve().parents[2]` из
# site-packages промахивается мимо `engine/` — движок физически лежит в /app, а
# не рядом с копией пакета. Editable-ссылка на /app сохраняет тот же путь для
# `__file__`, что и в репозитории. `--no-deps`: зависимости уже стоят из
# lockfile, и pip не имеет права дотянуть что-то мимо хэшей;
# `--no-build-isolation`: зависимости сборки (setuptools из [build-system])
# тоже стоят из lockfile с хэшами, а не скачиваются pip'ом в изолированное
# окружение без хэшей.
RUN pip install --no-cache-dir --no-cache --no-deps --no-build-isolation -e .

# Методика — данные управляющей компании (docs/furca/plan.md, «Данные
# предметной области лежат вне репозитория»). В образ не запекается: том
# `docker-compose.yml` монтирует её снаружи в /app/data, здесь для неё
# нарочно нет ни COPY, ни каталога-заглушки — пустой каталог маскировал бы
# отсутствие монтирования вместо явного отказа на старте
# (`domain.check_environment`).

# Не root (F-003, аудит 12.10). Все сервисы стенда — один образ, и до этого
# бот, MCP, веб и обход работали от uid 0: компрометация любого из них давала
# root в контейнере с учётными данными базы и записью в тома состояния и
# методики. Номер фиксирован (10001), а не отдан `useradd` на выбор: на него
# ссылается одноразовый `chown` существующих томов (docs/08-deploy.md, §8.3.1),
# и плавающий номер сделал бы эту инструкцию неверной при пересборке.
#
# Каталоги томов создаются здесь и принадлежат пользователю: новый пустой
# именованный том наследует владельца каталога образа, и свежий стенд
# поднимается без ручных шагов. Уже существующие тома хранят старого владельца
# (root) — для них нужен тот самый разовый `chown`. `/app/data` не создаётся —
# см. выше: пустой каталог маскировал бы отсутствие монтирования.
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --create-home --home-dir /home/app app \
    && mkdir -p /app/state /app/frames /app/methodology \
    && chown app:app /app/state /app/frames /app/methodology
USER app

# Установка от root не доказывает, что app читает код. До принятия образа
# проверяем все скопированные файлы и входы приложений фактическим uid/gid.
RUN python tools/image_preflight.py bot web walk mcp

# Версия сборки (T246, #201). Внутри контейнера нет ни `.git`, ни репозитория,
# поэтому спросить git о версии некому — значение обязано попасть в образ при
# сборке. Аргумент стоит здесь, а не выше: он меняется на каждой сборке и выше
# обнулял бы кеш системных слоёв. Значения по умолчанию нет намеренно: образ,
# собранный мимо процедуры, обязан отвечать «неизвестна», а не выглядеть целым.
ARG BUILD_SHA=""

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    BUILD_SHA=$BUILD_SHA

# Здоровье процесса, а не HTTP-порта: бот не поднимает никакого сервера
# (plan.md, «bot → наружу. Только Telegram»). `python -m src.bot` в CMD — тот
# же процесс, что и в `pgrep`.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD pgrep -f "python -m src.bot" > /dev/null || exit 1

CMD ["python", "-m", "src.bot"]
