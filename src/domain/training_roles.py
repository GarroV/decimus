"""Должности экрана «Обучение»: курс → должность по названию и нормы (docs/20-training.md).

Отчёт команды обучения по iSpring считает обученность по шести должностям. Курс относится к
должности **по названию**: в каждой стране оно на своём языке («Пиццамейкер — курс»,
«Pica majstor — Kurs», «Manager de tură — Curs», «Store manager - Course»). Курс, который не
распознался, остаётся в «Все курсы» и в списке курсов, но ни в одну должность не попадает —
на экране это видно в списке курсов (колонка «Должность» пуста).

**Начали** — назначения, у которых статус не «не начат» (`assigned - not_started`), как в
отчёте. **Активность** = начали / назначено, **обученность** = завершили / назначено.
Нормы отчёта: от 80% — хорошо, ниже 60% — плохо.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .training_metrics import Counters, percent

#: Нормы отчёта, проценты.
NORM_GOOD = 80.0
NORM_BAD = 60.0

#: База знаний: общий префикс статей обучения.
KB_BASE = "https://knowledgebase.dodois.com/next/article/1afb0b0f-477e-4a06-897a-b1035f96fc7d/"


@dataclass(frozen=True)
class Role:
    key: str
    #: Части названия курса: любая нашлась в названии — курс этой должности.
    words: tuple[str, ...]
    #: Статья базы знаний про обучение этой должности.
    article: str


#: Порядок важен: тестомес раньше пиццамейкера («Hamur Ustası (Pizzacı)» — тестомес),
#: «manager de tură», «shift manager», «vardiya müdürü» раньше просто «manager»/«müdür».
ROLES: tuple[Role, ...] = (
    Role(
        "doughmaker",
        ("тестомейкер", "тестомесач", "dough", "aluat", "testo", "hamur", "preparador de masa"),
        "438787f0-0be0-4ec3-91b7-b2d8e7304492",
    ),
    Role(
        "pizzamaker",
        (
            "пиццамейкер",
            "пиццамейкэр",
            "пицар",
            "pizza maker",
            "pizzamaker",
            "pizza-maker",
            "pica majstor",
            "picų",
            "pizzaman",
            "pizzer",
            "pizzacı",
            "pitsameister",
        ),
        "50d2c7db-b02d-4d83-8415-0e1b97cfa357",
    ),
    Role(
        "cashier",
        (
            "кассир",
            "касиер",
            "cashier",
            "casier",
            "kasir",
            "kasjer",
            "blagajn",
            "kasinink",
            "kassapidaja",
            "cajero",
        ),
        "50d2c7db-b02d-4d83-8415-0e1b97cfa357",
    ),
    Role(
        "courier",
        (
            "курьер",
            "куриер",
            "ourier",  # и «Сourier» с кириллической «С»
            "curier",
            "kurir",
            "kurier",
            "kurjer",
            "kurye",
            "dostavlja",
            "repartidor",
            "kurjeris",
        ),
        "08def3bb-bafe-4dfe-8112-4bd485648ccc",
    ),
    Role(
        "shift",
        (
            "менеджер смены",
            "shift supervisor",
            "shift manager",
            "manager de tură",
            "manager de tura",
            "menadžer smene",
            "menadzer smene",
            "kierownik zmiany",
            "pamainos vadov",
            "encargado de turno",
            "encargado del turno",
            "vardiya",
        ),
        "c58f4cb5-e533-440d-ab6b-f76b8b7d3d2f",
    ),
    Role(
        "store",
        (
            "управляющ",
            "менеджер",
            "store manager",
            "restaurant manager",
            "manager de restaurant",
            "upravnik",
            "menadžer",
            "menadzer",
            "administrator",
            "müdür",
            "kierownik restauracji",
            "restorano vadov",
            "gerente",
        ),
        "d4198e0e-995d-404f-a4ef-878f70679bca",
    ),
)

#: Статьи блока «Материалы»: ключ текста, id статьи. Первая — «начать отсюда».
ARTICLES: tuple[tuple[str, str], ...] = (
    ("login", "40569587-6f64-42a5-9239-7eeed84aee33"),
    ("pizzamaker", "50d2c7db-b02d-4d83-8415-0e1b97cfa357"),
    ("universal", "438787f0-0be0-4ec3-91b7-b2d8e7304492"),
    ("courier", "08def3bb-bafe-4dfe-8112-4bd485648ccc"),
    ("shift", "c58f4cb5-e533-440d-ab6b-f76b8b7d3d2f"),
    ("store", "d4198e0e-995d-404f-a4ef-878f70679bca"),
)

_SPACES = re.compile(r"[\s _\-–—]+")


def _norm(title: str) -> str:
    return _SPACES.sub(" ", title.casefold()).strip()


_ROLE_WORDS = tuple((role.key, tuple(_norm(word) for word in role.words)) for role in ROLES)


def role_of(title: str) -> str | None:
    """Должность курса по названию; не распознан — `None`."""
    text = _norm(title)
    for key, words in _ROLE_WORDS:
        if any(word in text for word in words):
            return key
    return None


def article_url(article_id: str) -> str:
    return KB_BASE + article_id


def started(c: Counters) -> int:
    """Начали: всё назначенное, кроме «не начат»."""
    return max(0, c.assigned - c.not_started)


def activity_pct(c: Counters) -> float | None:
    return percent(started(c), c.assigned)


def band(pct: float | None) -> str:
    """Полоса нормы: `good` от 80%, `mid` 60–79%, `bad` ниже 60%, `none` — нет данных."""
    if pct is None:
        return "none"
    if pct >= NORM_GOOD:
        return "good"
    if pct >= NORM_BAD:
        return "mid"
    return "bad"
