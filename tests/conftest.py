"""Общая оснастка тестов движка.

Движок запускается подпроцессом — так же, как его будет звать `domain` (см.
`docs/furca/plan.md`, раздел «Архитектура»). Импортировать его в тесты нельзя:
контракт import-linter запрещает импорт `engine` из кода продукта, и тесты не
должны учить обходить это правило.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import db_names
import pytest

ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "engine" / "audit.py"
REPORT = ROOT / "engine" / "report.py"
DATA = ROOT / "data"
EXAMPLES = ROOT / "examples"

#: Методика, по которой идёт набор тестов (T141). Синтетическая и лежит в git:
#: боевая живёт вне репозитория (D002) и её правит управляющая компания — пока
#: тесты читали её, добавленное в данные слово красило нашу сборку, и применение
#: новой карты слов требовало правки тестов тем же движением.
#:
#: Настоящие здесь только идентификаторы (коды пунктов и зон, классы, ставки
#: вычетов): ими продукт связывает сущности, и в репозитории они были и раньше.
#: Формулировки, названия зон, критерии и подсказки выдуманы —
#: см. `tests/methodology/README.md`.
TEST_DATA = ROOT / "tests" / "methodology"


def методика_со_сроком(tmp: Path, days: object) -> Path:
    """Копия синтетической методики с другим `plan_due_days` (D617): проверить источник срока."""
    куда = tmp / "methodology-plan-due"
    shutil.copytree(TEST_DATA, куда)
    файл = куда / "scoring.json"
    ставки = json.loads(файл.read_text(encoding="utf-8"))
    ставки["plan_due_days"] = days
    файл.write_text(json.dumps(ставки, ensure_ascii=False), encoding="utf-8")
    return куда


# Причина пропуска одна на все тесты: методика и боевые проверки лежат вне git
# (решение D002), поэтому на чужой машине их может не быть.
NO_DATA = not (DATA / "checklist.csv").exists()
NO_EXAMPLES = not (EXAMPLES / "belgrade-1" / "inspection.json").exists()

requires_data = pytest.mark.skipif(
    NO_DATA, reason="нет data/checklist.csv — методика вне git (D002)"
)
requires_examples = pytest.mark.skipif(
    NO_EXAMPLES, reason="нет examples/belgrade-1 — боевые проверки вне git (D002)"
)


@dataclass(frozen=True)
class Run:
    """Результат запуска команды движка."""

    code: int
    out: str
    err: str

    @property
    def text(self) -> str:
        return self.out + self.err


def run_engine(
    script: Path,
    *args: str,
    cwd: Path,
    state: Path | None = None,
    env_extra: dict[str, str] | None = None,
    data_dir: Path | None = None,
) -> Run:
    """Запустить скрипт движка в отдельном процессе.

    Путь к состоянию передаётся через `INSPECTION_FILE` — тот же механизм,
    которым бот разводит проверки по чатам. `env_extra` нужен тестам, которые
    имитируют машину без рабочего рендерера PDF.

    **Методика передаётся явно и по умолчанию синтетическая** (T141). Без
    `CHECKLIST_DIR` движок берёт данные из своей копии рядом со скриптом, то
    есть из боевого `data/`, — и тогда правка методики управляющей компанией
    красит прогон. `data_dir=DATA` пишется в тесте руками и означает «этому
    тесту нужна именно боевая методика»; такой тест обязан быть помечен
    `requires_data`. Молчаливого варианта здесь нет намеренно: боевой якорь
    97.5 %/97 %, посчитанный по синтетическому набору, сошёлся бы по совпадению
    ставок и долей — и перестал бы что-либо стеречь, не покраснев ни разу.
    """
    env = dict(os.environ)
    if state is not None:
        env["INSPECTION_FILE"] = str(state)
    if data_dir is not None:
        env["CHECKLIST_DIR"] = str(data_dir)
    else:
        # `setdefault`, а не присваивание: тест, подставивший движку свою
        # методику через `monkeypatch.setenv("CHECKLIST_DIR", ...)`, должен
        # получить именно её. Из оболочки запускающего переменная сюда попасть
        # не может — её снимает `_методика_не_протекает_из_оболочки`.
        env.setdefault("CHECKLIST_DIR", str(TEST_DATA))
    env.update(env_extra or {})
    p = subprocess.run(  # noqa: S603 — аргументы собираем сами, ввода извне тут нет
        [sys.executable, str(script), *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
    )
    return Run(p.returncode, p.stdout, p.stderr)


@pytest.fixture(autouse=True)
def _exercise_existing_action_plan_capabilities(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep testing the retained workflow; pause tests explicitly unset this opt-in.

    Production defaults to paused. This suite also protects the archived implementation
    from regressions while it is paused; no database records or old tests are discarded.
    """
    if "ACTION_PLANS_ENABLED" not in os.environ:
        monkeypatch.setenv("ACTION_PLANS_ENABLED", "1")


#: Модули, которые вызывают распознавание напрямую как вызов модели за счёт УК.
#: С пространствами (миграции 0155–0161) вызов без пространства отклоняется
#: (`ModelScopeMissing`), а в продукте пространство ставит веб/бот/MCP до вызова.
#: Отказ без пространства проверяют отдельные тесты — у них этой обёртки нет.
_HQ_SCOPED_MODULES = ("test_recognize_", "test_mcp_import_match")


@pytest.fixture(autouse=True)
def _explicit_hq_model_scope(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """Прямые вызовы распознавания в тестах идут явно за счёт УК (tenant HQ)."""
    if not request.module.__name__.startswith(_HQ_SCOPED_MODULES):
        yield
        return
    from src.db import model_connections
    from src.domain.model_usage import usage_scope

    # These direct-model unit tests exercise the retained legacy key source.
    # Connection policy/fail-closed behaviour is tested in test_model_connections.
    monkeypatch.setattr(model_connections, "rows", lambda tenant: None)
    with usage_scope(tenant="HQ"):
        yield


CHECKLIST_DIR_VAR = "CHECKLIST_DIR"


@pytest.fixture(autouse=True)
def _письма_не_протекают_между_тестами() -> Iterator[None]:
    """Кэш готовых писем (#696) живёт в процессе — тест его не наследует."""
    from src.report.letters import clear_letter_cache

    clear_letter_cache()
    yield
    clear_letter_cache()


@pytest.fixture(autouse=True)
def _методика_не_протекает_из_оболочки(monkeypatch: pytest.MonkeyPatch) -> None:
    """`CHECKLIST_DIR` не достаётся тесту, который её не просил (T141).

    Переменная решает, по какой методике считает движок. Оставленная в оболочке
    (например, после ручного прогона на копии), она увела бы весь набор на чужие
    данные, и падало бы это не там, где причина. Тест, которому нужна своя
    методика, ставит переменную сам — автоматическая фикстура срабатывает раньше
    запрошенных явно, и его `setenv` ложится уже поверх снятой.
    """
    monkeypatch.delenv(CHECKLIST_DIR_VAR, raising=False)


@pytest.fixture
def workdir(tmp_path: Path) -> Path:
    """Пустая рабочая папка проверки — аналог папки на чат."""
    d = tmp_path / "chat-1"
    d.mkdir()
    return d


@pytest.fixture
def audit(workdir: Path) -> Callable[..., Run]:
    """Вызов `audit.py` в рабочей папке с состоянием `inspection.json` в ней."""

    def call(*args: str) -> Run:
        return run_engine(AUDIT, *args, cwd=workdir, state=workdir / "inspection.json")

    return call


@pytest.fixture
def report(workdir: Path) -> Callable[..., Run]:
    """Вызов `report.py` в той же рабочей папке."""

    def call(*args: str, env_extra: dict[str, str] | None = None) -> Run:
        return run_engine(
            REPORT, *args, cwd=workdir, state=workdir / "inspection.json", env_extra=env_extra
        )

    return call


@pytest.fixture
def started(audit: Callable[..., Run]) -> Callable[..., Run]:
    """Начатая проверка: минимальная шапка, дальше можно добавлять записи."""
    r = audit("init", "--unit", "Тестовая", "--auditor", "Тест", "--date", "2026-08-21")
    assert r.code == 0, r.text
    return audit


@pytest.fixture
def no_renderer(tmp_path: Path) -> dict[str, str]:
    """Окружение, в котором ни один рендерер PDF не работает.

    Проверяем именно поведение при провале сборки: заглушка `wkhtmltopdf`
    падает, chromium в урезанном PATH не находится, а импорт `weasyprint`
    подменён модулем, который бросает исключение.
    """
    stub_bin = tmp_path / "stub-bin"
    stub_bin.mkdir()
    wk = stub_bin / "wkhtmltopdf"
    wk.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    wk.chmod(0o755)
    stub_lib = tmp_path / "stub-lib"
    stub_lib.mkdir()
    (stub_lib / "weasyprint.py").write_text(
        "raise ImportError('рендерер недоступен — заглушка теста')\n", encoding="utf-8"
    )
    return {"PATH": f"{stub_bin}:/usr/bin:/bin", "PYTHONPATH": str(stub_lib)}


@pytest.fixture
def domain_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Окружение блока `domain`: синтетическая методика, состояние — во временной папке.

    Методика — `tests/methodology` (T141): боевую правит управляющая компания, и
    пока набор читал её, добавленное в данные слово красило нашу сборку. Тесту,
    которому нужна именно боевая, — фикстура `live_data_env`.

    Рабочий каталог тоже уводится во временный: блок отказывается работать при
    форке чек-листа рядом (`checklist_data/`), и проверять это на настоящем
    репозитории нельзя. Возвращается каталог состояния (`STATE_DIR`).
    """
    state = tmp_path / "state"
    monkeypatch.setenv("AUDIT_DATA_DIR", str(TEST_DATA))
    monkeypatch.setenv("STATE_DIR", str(state))
    # Хранилище версий из окружения разработчика превратило бы мастер бота в
    # выбор между его чек-листами (волна 3): тесты, которые о нём не знают,
    # видят один чек-лист, как в проде до хранилища.
    monkeypatch.delenv("MCP_CHECKLIST_STORE", raising=False)
    monkeypatch.chdir(tmp_path)
    return state


@pytest.fixture
def live_data_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Окружение блока на БОЕВОЙ методике — для тестов о ней самой.

    Таких тестов должно быть мало, и каждый обязан объяснять, почему ему нужна
    именно она: боевой якорь на `examples/` (97.5 %/97 %), проверка полноты
    каталога управляющей компании, живой замер быстрого пути. Всё остальное
    идёт через `domain_env` и синтетическую методику — иначе правка данных
    управляющей компанией снова начнёт красить нашу сборку (T141).

    Такой тест обязан быть помечен `requires_data`: боевая методика лежит вне
    git (D002), и на чужой машине её нет.
    """
    state = tmp_path / "state"
    monkeypatch.setenv("AUDIT_DATA_DIR", str(DATA))
    monkeypatch.setenv("STATE_DIR", str(state))
    monkeypatch.chdir(tmp_path)
    return state


@pytest.fixture
def data_copy(tmp_path: Path) -> Path:
    """Копия синтетической методики, которую тесту можно портить."""
    dst = tmp_path / "data-copy"
    shutil.copytree(TEST_DATA, dst)
    return dst


@pytest.fixture
def live_data_copy(tmp_path: Path) -> Path:
    """Копия БОЕВОЙ методики — для тестов о ней самой (см. `live_data_env`).

    Копия, а не сам каталог: тест может запустить по ней инструмент, который
    пишет рядом свои файлы, а боевая методика лежит вне git (D002) и
    восстановить её было бы неоткуда. Такой тест обязан быть помечен
    `requires_data`.
    """
    dst = tmp_path / "live-data-copy"
    shutil.copytree(DATA, dst)
    return dst


# --- Оснастка блока `db` (T091, T093) ----------------------------------------
#
# `psycopg` — зависимость этого блока (добавлена в pyproject.toml), а не
# всего проекта, поэтому ниже он импортируется только внутри тела фикстуры, а
# не на уровне модуля: голый `import psycopg` здесь означал бы, что сбор
# ВСЕГО `tests/` падает целиком, пока зависимость не поставлена в текущее
# окружение прогона (проверено: без этого приёма `pytest tests` не собирает
# ни одного теста, включая те, что к `db` отношения не имеют).

DATABASE_URL_VAR = "DATABASE_URL"

#: Строка подключения запускающего, снятая ОДИН РАЗ при сборе тестов. Дальше
#: она из окружения убирается (`_база_не_видна_сама_собой`), поэтому читать её
#: во время теста уже неоткуда — и это единственное место, где она берётся.
BASE_DSN = os.environ.get(DATABASE_URL_VAR, "")

#: Базы рядом нет. Отдельный флаг, а не просто `not BASE_DSN` по месту: его
#: читает сводка прогона, и без него отсутствие базы было неотличимо от
#: «нечего проверять» — 339 тестов пропускались молча, а гейт оставался
#: зелёным (задача #207).
NO_DB = not BASE_DSN

requires_db = pytest.mark.skipif(
    not BASE_DSN,
    reason=f"нет {DATABASE_URL_VAR} — тесты блока db идут только с настоящим Postgres рядом",
)


#: Подключения ПОВЫШЕННЫХ ПОЛНОМОЧИЙ: владелец схемы и администратор снятия.
#: Снимаются вместе с `DATABASE_URL` — и это не симметрия ради красоты. Их
#: выдаёт `.env`, а `.env` попадает в прогон целиком при первом же импорте
#: точки входа (`load_dotenv` там стоит на уровне модуля и срабатывает уже на
#: СБОРЕ тестов, до первого теста). Дальше `web_access._managing` берёт первым
#: `DATABASE_RETRACTION_URL` — и заведение учёток уходило в базу стенда вместо
#: одноразовой. Так набор `test_db_web_access.py` падал 39 тестами в общем
#: прогоне и проходил в одиночку (#356), а до падения успевал ПИСАТЬ в чужую
#: базу.
ПОВЫШЕННЫЕ_ПОДКЛЮЧЕНИЯ = ("DATABASE_ADMIN_URL", "DATABASE_RETRACTION_URL")


@pytest.fixture(autouse=True)
def _база_не_видна_сама_собой(monkeypatch: pytest.MonkeyPatch) -> None:
    """`DATABASE_URL` не достаётся тесту, который её не просил (T123).

    С задачи T123 продукт ходит в базу сам — на завершении проверки. Значит,
    любой тест бота, доводящий разговор до отчёта, при выставленной в оболочке
    переменной начал бы писать в базу разработчика, и один и тот же набор вёл
    бы себя по-разному с базой и без неё. Ровно этот разлад сверка со спекой
    однажды уже поймала, поэтому переменная выдаётся только через фикстуры
    `db_env`/`pg_dsn`, то есть тем, кто просит базу явно.

    Автоматическая фикстура ставится раньше запрошенных явно, поэтому `db_env`
    выставляет свою строку уже поверх снятой.
    """
    monkeypatch.delenv(DATABASE_URL_VAR, raising=False)
    for имя in ПОВЫШЕННЫЕ_ПОДКЛЮЧЕНИЯ:
        monkeypatch.delenv(имя, raising=False)


#: Язык интерфейса до начала проверки (T131). В прогоне он обязан быть таким
#: же, как на боевом стенде, — иначе набор ведёт себя по-разному у того, кто
#: держит переменную в оболочке ради демо, и у того, кто её не задаёт.
UI_LANG_VAR = "BOT_UI_LANG"


@pytest.fixture(autouse=True)
def _язык_интерфейса_не_протекает_из_оболочки(monkeypatch: pytest.MonkeyPatch) -> None:
    """`BOT_UI_LANG` не достаётся тесту, который её не просил (T131).

    Переменная задаёт язык разговора ДО начала проверки, то есть приветствие и
    весь мастер. Оставленная в оболочке (например, после ручного прогона демо),
    она перекрасила бы половину набора тестов бота в английский, и падало бы
    это не там, где причина. Тест, которому нужен язык стенда, ставит его сам.
    """
    monkeypatch.delenv(UI_LANG_VAR, raising=False)


@pytest.fixture(autouse=True)
def _сведение_комментария_не_уходит_в_сеть(monkeypatch: pytest.MonkeyPatch) -> None:
    """Дешёвая модель сведения комментария (#443) в тестах не зовётся никогда.

    Кадр в занятую пару идёт через `src.bot.merged.merge_wording`, и без
    подмены тест с ключом в оболочке ушёл бы к провайдеру, а без ключа —
    проверял бы отказ по «ключ не задан», то есть не то. По умолчанию модель
    «недоступна»; тест, которому нужен её ответ, подменяет её сам
    (`bot_harness.stub_merge`) поверх этой.
    """
    from src.recognize.errors import ModelUnavailable

    def недоступна(previous: str, words: str, **kw: object) -> str:
        raise ModelUnavailable("сведение комментария в тестах не подменено")

    monkeypatch.setattr("src.bot.merged.merge_wording", недоступна)


@pytest.fixture(autouse=True)
def _бот_без_базы_знает_своих(monkeypatch: pytest.MonkeyPatch) -> None:
    """Опознание бота по привязке без базы: свой человек стенда привязан к учётке УК.

    Отказ базы привязок бот читает как отказ в доступе (ревью #340, п.6), и
    тест бота без базы иначе не дошёл бы ни до одного обработчика. До D520
    своего пускал список `ALLOWED_TELEGRAM_IDS` при ответе «привязки не было»;
    списка больше нет, вход — только привязка, поэтому по умолчанию любой ID,
    кроме постороннего (`bot_harness.STRANGER_ID`), привязан к живой учётке УК
    с полевой ролью. Тест, которому нужна другая привязка, передаёт свою
    `BindingCache(standing=…)`.
    """
    from bot_harness import STRANGER_ID, bound_to_hq

    from src.db.bot_links import NEVER_BOUND, Standing

    def standing(tg: int) -> Standing:
        return NEVER_BOUND if tg == STRANGER_ID else bound_to_hq(tg)

    monkeypatch.setattr("src.bot.access._standing_from_db", standing)


@pytest.fixture(autouse=True)
def выборы_языка(monkeypatch: pytest.MonkeyPatch) -> dict[int, str]:
    """Выбор языка бота (D303) в тестах без базы — словарь в памяти, свой на тест.

    Без подмены бот спрашивал бы базу о выборе на каждом сообщении, а кэш
    процесса (`lang_choice.CHOICES`) переносил бы выбор одного теста в
    следующий. Тест, которому нужен выбор, берёт этот словарь по имени фикстуры.
    """
    from src.bot import lang_choice

    выборы: dict[int, str] = {}

    def записать(telegram_id: int, lang: str) -> None:
        выборы[telegram_id] = lang

    monkeypatch.setattr(lang_choice, "_load_from_db", выборы.get)
    monkeypatch.setattr(lang_choice, "_save_to_db", записать)
    monkeypatch.setattr(lang_choice, "CHOICES", lang_choice.LangChoices())
    return выборы


@pytest.fixture(autouse=True)
def _правка_ответом_не_уходит_в_сеть(monkeypatch: pytest.MonkeyPatch) -> None:
    """Дешёвая модель правки ответом (#454) в тестах не зовётся никогда.

    Ответ на запись сначала идёт в `src.bot.routers.correct.revise_finding`. По
    умолчанию модель отвечает «другое нарушение» — тогда ответ идёт прежним
    разбором заново, и тесты этого разбора проверяют то, что проверяли до
    #454. Тест, которому нужна правка текста или отказ, подменяет её сам
    (`bot_harness.stub_revise`) поверх этой.
    """
    from src.recognize.revise import Revision

    def другое(**kw: object) -> Revision:
        return Revision(kind="other", text="")

    monkeypatch.setattr("src.bot.routers.correct.revise_finding", другое)


@pytest.fixture(autouse=True)
def _предел_обхода_свой_у_теста(monkeypatch: pytest.MonkeyPatch) -> None:
    """Счётчик частоты обхода (`walk_rate`) живёт в процессе — у каждого теста
    свой, иначе запросы одного теста съедали бы предел следующего."""
    from src.web import walk_rate

    monkeypatch.setattr(walk_rate, "CHAT_RATE", walk_rate.ChatRate())


@pytest.fixture
def pg_dsn() -> Iterator[str]:
    """DSN одноразовой базы данных со свежо накатанной схемой блока `db`.

    Имя — время создания и случайный хвост (`tests/db_names.py`), поэтому параллельный тестовый
    прогон не топчет чужую базу того же имени. Обслуживающее подключение идёт
    к базе `postgres` — из своей же базы `DROP DATABASE` не выполнить. Ни
    настоящие данные проекта, ни база любого другого блока не трогаются:
    каждый тест поднимает и удаляет полностью свою.
    """
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo

    from src.db.migrate import apply_migrations

    maintenance_dsn = make_conninfo(BASE_DSN, dbname="postgres")
    dbname = db_names.new_name()
    create = sql.SQL("create database {}").format(sql.Identifier(dbname))
    drop = sql.SQL("drop database if exists {} with (force)").format(sql.Identifier(dbname))

    with db_names.maintenance_connect(maintenance_dsn) as conn:
        conn.execute(create)
    try:
        dsn = make_conninfo(BASE_DSN, dbname=dbname)
        apply_migrations(dsn)
        yield dsn
    finally:
        # Пул держит соединения к этой базе и переподключал бы их к удалённой.
        from src.db.pool import close_pools

        close_pools()
        with psycopg.connect(maintenance_dsn, autocommit=True) as conn:
            conn.execute(drop)


#: Роль приложения (миграция `0004`). Тесты блока идут под ней, а не под
#: суперпользователем, и это не педантизм: суперпользователь обходит RLS
#: всегда, поэтому под ним любая проверка политик зелена по неверной причине.
APP_ROLE = "dodo_audit_app"

#: Пароль роли приложения, если на этой машине к Postgres ходят по паролю.
#: Пусто — подключение идёт без него (peer/trust), как на машине разработчика.
APP_PASSWORD_VAR = "DATABASE_APP_PASSWORD"


def app_role_dsn(admin_dsn: str, *, space: str | None = None) -> str:
    """Та же база, но под ролью приложения.

    Пароль привилегированной роли отбрасывается намеренно: он от другой роли, и
    подставленный сюда дал бы отказ аутентификации вместо понятного «у роли
    приложения нет пароля».
    """
    from psycopg.conninfo import conninfo_to_dict, make_conninfo

    params = {k: v for k, v in conninfo_to_dict(admin_dsn).items() if k != "password"}
    params["user"] = APP_ROLE
    if space is not None:
        # Пространство соединения по умолчанию (`src/db/space.py`).
        params["options"] = f"-c decimus.space={space}"
    password = os.environ.get(APP_PASSWORD_VAR)
    if password:
        params["password"] = password
    return make_conninfo(**params)


@pytest.fixture
def db_env(pg_dsn: str, monkeypatch: pytest.MonkeyPatch) -> str:
    """`DATABASE_URL` тестовой базы — так, как его читает `db.config.check_environment`.

    Подключение идёт под ролью приложения, а не под той, что создавала базу:
    именно так продукт ходит в базу на площадке (T111). Весь остальной набор
    тестов блока заодно становится проверкой того, что выданных этой роли прав
    хватает на настоящую работу — слив, справочник, выгрузку кадров.
    """
    # Функции базы и сами тесты ходят здесь напрямую, мимо дверей, которые ставят
    # пространство (F-037): соединение этой строки по умолчанию — служебное
    # пространство. Двери в тех же тестах ставят своё поверх (`set_config`);
    # изоляцию и «без пространства — отказ» проверяет `test_db_space_isolation.py`
    # на строке без этой настройки.
    dsn = app_role_dsn(pg_dsn, space="*")
    monkeypatch.setenv(DATABASE_URL_VAR, dsn)
    # Подтверждение проверки с D2/D3 читает срок плана из методики (D617). Тест,
    # который методику не выбирал, получает синтетическую, а не ту, что в оболочке.
    if not os.environ.get("AUDIT_DATA_DIR"):
        monkeypatch.setenv("AUDIT_DATA_DIR", str(TEST_DATA))
    return dsn


#: Явный отказ от браузерных тестов на машине без Chromium. Без него отсутствие
#: браузера — падение, а не пропуск (#1409): тихий пропуск откатил п. 6 фидбека,
#: и зелёный прогон этого не показал, потому что в CI браузера не было вовсе.
NO_BROWSER_VAR = "AUDIT_NO_BROWSER"
_CFT = Path.home() / (
    ".cache/chrome-for-testing/chrome/mac_arm-154.0.8037.57/"
    "chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
)


def chromium_executable(playwright_chromium_path: str | None = None) -> str:
    """Путь к Chromium для браузерного теста; нет браузера — тест ПАДАЕТ.

    Порядок: `WALK_CHROME_BIN`, затем Chromium Playwright (`playwright install
    chromium`), затем Chrome for Testing по документированному пути. Пропуск
    возможен только по явному `AUDIT_NO_BROWSER=1` — и он слышен в причине.
    """
    candidates = [os.environ.get("WALK_CHROME_BIN"), playwright_chromium_path, str(_CFT)]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    message = (
        "Chromium не найден: браузерные тесты не проверили ничего. Поставьте "
        "`playwright install chromium` или задайте WALK_CHROME_BIN"
    )
    if os.environ.get(NO_BROWSER_VAR):
        pytest.skip(f"{message} ({NO_BROWSER_VAR} задана — прогон неполный)")
    pytest.fail(message, pytrace=False)


#: Переменная, которой прогон объявляется ПОЛНЫМ. В таком прогоне пропуск из-за
#: отсутствия данных — не «нечего проверять», а неполная проверка, выданная за
#: полную, и набор обязан об этом сказать кодом возврата.
REQUIRE_DATA_VAR = "AUDIT_REQUIRE_DATA"


def pytest_sessionstart(session: pytest.Session) -> None:
    """Перед прогоном с базой — убрать базы, брошенные оборванными прогонами (#565).

    Только в главном процессе: рабочие `xdist` стартуют одновременно и
    убирали бы одно и то же наперегонки.
    """
    if NO_DB or hasattr(session.config, "workerinput"):
        return
    from psycopg.conninfo import make_conninfo

    # Недоступная база — отказ одной строкой до прогона, а не сотни ERROR в фикстурах (#1849).
    db_names.require_reachable(make_conninfo(BASE_DSN, dbname="postgres"))
    try:
        удалено = db_names.sweep(make_conninfo(BASE_DSN, dbname="postgres"))
    except Exception as exc:
        print(f"[тесты] уборка брошенных тестовых баз не удалась: {type(exc).__name__}")
        return
    if удалено:
        print(f"[тесты] удалено брошенных тестовых баз: {len(удалено)}")


def pytest_terminal_summary(terminalreporter: pytest.TerminalReporter) -> None:
    """Сказать вслух, что прогон был неполным, если данных на машине не было.

    Без этого отсутствие `data/`, `examples/` или поднятой базы выглядит как
    обычный зелёный прогон: тесты не падают, они пропускаются, и «N passed»
    ничем не отличается от полного набора. На стройке это уже стоило блоку
    исчезнувшего регрессионного якоря — он не заметил, что копия завелась без
    эталонов (задача #175), а позже — 339 тестов блока `db` и MCP, которые
    пропускались на каждом прогоне, пока гейт считался зелёным (задача #207).
    """
    if not (NO_DATA or NO_EXAMPLES or NO_DB):
        return
    чего_нет = [
        имя
        for имя, нет in (
            ("data/", NO_DATA),
            ("examples/", NO_EXAMPLES),
            ("базы (DATABASE_URL)", NO_DB),
        )
        if нет
    ]
    пропущено = len(terminalreporter.stats.get("skipped", []))
    terminalreporter.write_sep(
        "=",
        f"ПРОГОН НЕПОЛНЫЙ: нет {', '.join(чего_нет)} — пропущено тестов: {пропущено}",
        red=True,
        bold=True,
    )
    if os.environ.get(REQUIRE_DATA_VAR):
        terminalreporter.write_line(
            f"{REQUIRE_DATA_VAR} задана — такой прогон полным не считается.", red=True
        )
        pytest.exit(f"нет {', '.join(чего_нет)}: прогон объявлен полным, но им не является", 1)


@pytest.fixture(autouse=True)
def model_usage_calls(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Учёт расхода модели (D537) не ходит в базу: вызовы собираются в список.

    Тест, которому важен учёт, берёт этот список параметром; тест самой записи
    (`tests/test_model_usage.py`) вызывает настоящую `record` — он держит её копию,
    снятую при импорте, до этой подмены.
    """
    calls: list[object] = []
    monkeypatch.setattr("src.db.model_usage.record", calls.append)
    return calls


@pytest.fixture(autouse=True)
def walk_log_steps(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Журнал шагов обхода (D710) не ходит в базу: шаги собираются в список.

    Тест, которому важен журнал, берёт список параметром; тест самой записи
    (`tests/test_walk_log.py`) вызывает настоящие `record` и `submit` — он держит их
    копии, снятые при импорте, до этой подмены.
    """
    steps: list[object] = []
    monkeypatch.setattr("src.db.walk_log.submit", steps.append)
    return steps


_UNTRUSTED_BLOCK = re.compile(
    r'\A<untrusted_data id="([0-9a-f]{32})" source="[A-Za-z0-9_-]*">\n'
    r'(.*)\n</untrusted_data id="\1">\Z',
    re.DOTALL,
)


def unwrap_untrusted(text: str) -> str:
    """Текст результата инструмента из блока `<untrusted_data>` (#1338).

    Сервер по HTTP отдаёт каждый текст результата `tools/call` в обёртке; тест,
    которому нужен сам текст, снимает её здесь. Необёрнутый текст — провал: так
    дверь, которая перестала оборачивать, не пройдёт незамеченной.
    """
    совпадение = _UNTRUSTED_BLOCK.match(text)
    assert совпадение, f"ответ по HTTP не обёрнут в untrusted_data: {text[:100]!r}"
    return совпадение.group(2)


def unwrap_untrusted_answer(answer: dict[str, Any]) -> dict[str, Any]:
    """Ответ JSON-RPC на `tools/call` с текстами результата, снятыми с обёртки.

    Отказ протокола (`error`) не оборачивается и возвращается как есть.
    """
    if "result" not in answer:
        return answer
    result = answer["result"]
    content = [
        {**блок, "text": unwrap_untrusted(блок["text"])} if "text" in блок else блок
        for блок in result["content"]
    ]
    return {**answer, "result": {**result, "content": content}}


@pytest.fixture(autouse=True)
def _деление_комментария_не_ходит_в_модель(monkeypatch: pytest.MonkeyPatch) -> None:
    """Бот делит комментарий на нарушения моделью (D718): тест её не зовёт.

    По умолчанию комментарий остаётся одной строкой — как до деления. Тест,
    которому нужно деление, ставит свою подмену `src.bot.lines.split_violations`
    поверх этой.
    """

    def whole(words: str, **_: object) -> tuple[str, ...]:
        return (" ".join(words.split()),)

    monkeypatch.setattr("src.bot.lines.split_violations", whole)
