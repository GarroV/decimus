"""Типы предметной области, которыми блок разговаривает с остальными.

Язык — параметр, никогда не константа: у пункта, зоны и оценки хранятся формулировки
на каждом языке отчёта (`LangTexts`, поле `<поле>_texts`), а выбирает вызывающий. Поэтому
`question`, `process`, `title` и `label` — методы с языком, а не поля.
"""

from __future__ import annotations

import datetime
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .errors import ValidationError

#: Код чек-листа по умолчанию — один на весь продукт (#347). Здесь, а не в
#: `edition.py`: модели не тянут за собой ни движок, ни хранилище, и импорт из
#: базы и домена не замыкается в кольцо. `edition.DEFAULT_CODE` — это он же.
DEFAULT_CHECKLIST_CODE = "bizdev"

#: Откуда взялась запись (решение D044). Со слов аудитора — за формулировку
#: отвечает он; распознано по кадру — не отвечает никто, и при предвычитке
#: отчёта такие записи аудитор перечитывает в первую очередь.
SOURCE_COMMENT = "comment"
SOURCE_PHOTO = "photo"
SOURCES = (SOURCE_COMMENT, SOURCE_PHOTO)

#: Языки, на которых можно напечатать отчёт, письмо и методику: колонки
#: `*_<яз>` в `data/checklist.csv`, `data/zones.csv`, `scoring.json` и ключи
#: каталогов постоянных текстов (`docs/40-languages.md`). Третий язык — строка
#: здесь, колонки в данных и словари; тест полноты
#: (`tests/test_lang_catalogs_complete.py`) падает на пропущенном переводе.
#: Движок (`engine/audit.py: LANGS`) не импортирует `src` по контракту слоёв и
#: держит свою копию — равенство проверяет тот же тест.
REPORT_LANGS = ("ru", "en", "tr")

#: Язык обязательных колонок методики (`question_ru`, `name_ru`): без них файл не
#: читается, поэтому откат «нет перевода — взять базовый» возможен только на него.
BASE_LANG = "ru"

#: Языки, на которых говорит аудитор: их предлагают бот и мини-апп при старте
#: проверки (`bot.keyboards.LANG_LABELS`). Это не те же самые языки, что у
#: отчёта: на одном говорят, на другом печатают, и список у них может разойтись.
SPEECH_LANGS = ("ru", "en")


#: Язык, на который откатывается методика, когда текста на запрошенном нет
#: (решение владельца по #1619: свой язык → английский → базовый).
FALLBACK_LANG = "en"


class LangTexts(dict[str, str]):
    """Тексты одного поля методики по языкам: `{"ru": …, "en": …, "tr": …}`.

    Строится один раз и не меняется: пункт, зона и оценка — неизменяемые значения, и
    словарь внутри них не должен оставлять лазейку. Остаётся `dict`, чтобы сравниваться
    с обычным словарём и проходить через `dataclasses.asdict`.
    """

    __slots__ = ()

    def _frozen(self, *_args: object, **_kwargs: object) -> Any:
        raise TypeError("тексты по языкам не меняются: соберите новый набор")

    __setitem__ = __delitem__ = __ior__ = _frozen
    clear = pop = popitem = setdefault = update = _frozen

    def __hash__(self) -> int:  # type: ignore[override]
        return hash(frozenset(self.items()))


def fallback_chain(lang: str) -> tuple[str, ...]:
    """Порядок языков, в котором ищется текст методики: свой, английский, остальные.

    Английский стоит перед русским намеренно: турецкий отчёт без перевода вопроса
    партнёру понятнее по-английски, чем по-русски. Правило одно на продукт и на движок
    (`engine/audit.py: fill_texts`), здесь его копия для экранов и бота.
    """
    chain = [lang, FALLBACK_LANG, *REPORT_LANGS]
    return tuple(dict.fromkeys(chain))


def lang_texts(row: Mapping[str, Any], field: str) -> LangTexts:
    """Тексты поля из строки-словаря: `<field>_<язык>` для каждого языка отчёта, что в ней есть.

    Нет колонки — языка в наборе нет вовсе (а не пустой строки): колонку, которой в
    файле нет, нельзя отличить от пустой клетки, и читатель выбирает сам, что с ней
    делать. Значение обрезается по краям.
    """
    return LangTexts(
        (lang, str(row.get(f"{field}_{lang}") or "").strip())
        for lang in REPORT_LANGS
        if f"{field}_{lang}" in row
    )


def pick_lang(obj: object, field: str, lang: str) -> str:
    """Текст поля `field` объекта на языке. Неизвестный язык — отказ, а не подстановка.

    Тексты лежат в `<field>_texts` (`LangTexts`). Молчаливый откат на русский дал бы
    партнёру отчёт, в котором часть текста внезапно не на его языке, и заметил бы это
    только он. Язык из `REPORT_LANGS`, которого нет в наборе (в файле методики нет такой
    колонки), даёт пустой текст.
    """
    if lang not in REPORT_LANGS:
        raise ValidationError(
            f"Язык «{lang}» в методике не заведён. Доступны: {', '.join(REPORT_LANGS)}"
        )
    try:
        texts: LangTexts = getattr(obj, f"{field}_texts")
    except AttributeError:
        raise ValidationError(f"У {type(obj).__name__} нет поля «{field}_texts»") from None
    # Колонки языка нет в файле методики — это пустой текст, как и пустая клетка: откат на
    # другой язык решает тот, кто показывает (`fallback_chain`), а не модель.
    return texts.get(lang, "")


def localized(
    row: Mapping[str, Any], field: str, lang: str, *, fall_back: Iterable[str] = ()
) -> str:
    """Значение `<field>_<lang>` из словаря-строки; пусто — то же поле на языках `fall_back`.

    Для строк, которые приходят словарём (CSV методики, снимок движка в базе),
    а не объектом. Откат — только там, где его просит вызывающий: он знает, на
    какой язык вправе вернуться экран; по умолчанию его нет.
    """
    for code in (lang, *fall_back):
        value = row.get(f"{field}_{code}")
        if value:
            return str(value)
    return ""


@dataclass(frozen=True)
class ChecklistItem:
    """Строка чек-листа. Ссылаться на пункт можно только кодом."""

    code: str
    kind: str
    process_texts: LangTexts
    question_texts: LangTexts
    levels: list[str]
    zones: list[str]
    days: int
    #: Общий блок обхода не меняет физическое место наблюдения.
    display_scope: str = "zone"
    applicability_texts: LangTexts = field(default_factory=LangTexts)
    countries: list[str] = field(default_factory=list)

    def process(self, lang: str) -> str:
        return pick_lang(self, "process", lang)

    def question(self, lang: str) -> str:
        return pick_lang(self, "question", lang)

    def applicability(self, lang: str) -> str:
        return pick_lang(self, "applicability", lang)

    def applies_to(self, zone: str) -> bool:
        """Пустой список зон и `*` означают «во всех зонах» — так же читает движок."""
        return not self.zones or self.zones == ["*"] or zone in self.zones


@dataclass(frozen=True)
class Zone:
    """Физическая зона пиццерии и её доля в оценке."""

    code: str
    title_texts: LangTexts
    share_pct: float

    def title(self, lang: str) -> str:
        return pick_lang(self, "title", lang)


@dataclass(frozen=True)
class Suggestion:
    """Что система предложила ДО того, как аудитор зафиксировал запись (D077, T181).

    Тройка та же, что у записи, — пункт, класс, зона: сравнивать имеет смысл
    только сравнимое. Что из неё аудитор поправил, отдельно не хранится нигде —
    это разница между ней и тройкой самой записи, и записанная третьей копией
    она разъехалась бы с парой, из которой считается, молча.

    `confidence` — доля от нуля до единицы или ничего. Ничего значит «её никто
    не измерял»: сверка со списком слов уверенности не считает вовсе, а ноль
    вместо неё был бы ложью — «система ни в чём не уверена» это осмысленное
    утверждение, и по нему управляющая компания ставит порог отбора.
    """

    code: str
    level: str
    zone: str
    confidence: float | None = None


#: Рекомендация без нарушения (D201, #375): совет команде у пункта, без вычета и
#: срока. С кодом `NOTE_CODE` — общая заметка не про пункт (D314), печатается в
#: конце отчёта. Коды здесь, а не в каждом потребителе: движок держит те же.
ADVICE_LEVEL = "R"
NOTE_CODE = "NOTE"
#: Записи без вычета: пару «пункт + зона» не занимают (#444), повтором не
#: удваиваются и прошлым нарушением не считаются.
NON_DEDUCTING = frozenset({"D0", ADVICE_LEVEL})

#: Пределы показания термометра, °C (#836): от морозильной камеры до жарочного
#: шкафа. Вне них число — мусор распознавания или опечатка, а не измерение.
READING_MIN_C = -60.0
READING_MAX_C = 500.0


@dataclass(frozen=True)
class Finding:
    """Зафиксированная запись проверки.

    `level = D0` — это не нарушение, а информационная запись (замер, настройка,
    фото продукта): такого уровня нет в ставках вычетов, поэтому он стоит ноль.
    `level = R` — рекомендация (`ADVICE_LEVEL`), тоже без вычета.
    """

    n: int
    code: str
    level: str
    zone: str
    text: str
    comment: str = ""
    photos: list[str] = field(default_factory=list)
    #: Зона не из списка этого пункта. Движок такую запись пропускает и лишь
    #: помечает — бот показывает пометку аудитору, чтобы тот перепроверил.
    zone_unusual: bool = False
    #: Аудитор отметил запись как повтор нарушения предыдущей проверки: вычет
    #: за неё удвоен (D191). Это РЕШЕНИЕ человека о цене, а не совпадение кода
    #: с историей: тот же код мог относиться к другому объекту, а исправленное
    #: и снова сломавшееся отличается от неисправленного.
    repeat: bool = False
    #: Источник записи из `SOURCES`. Пусто — источник не записан: так выглядят
    #: проверки, заведённые до D044, и их нельзя выдавать за слова аудитора.
    source: str = ""
    #: Предложение системы, рядом с которым запись появилась (D077, T181).
    #: Полями, а не вложенным объектом: слив берёт их с записи по имени, и
    #: разворачивать вложенность пришлось бы на границе блоков — то есть в
    #: третьем месте. Пусто во всех четырёх — предложения не было вовсе:
    #: запись заведена вручную или начата до T181. Это не то же самое, что
    #: «система предложила ровно это»: там поля заполнены и совпадают.
    #: Сырые слова аудитора об этом материале — то, что он сказал или написал
    #: ДО того, как из них получилась запись (T183). Текстом записи они не
    #: становятся намеренно: партнёру уходит формулировка по правилам фиксации,
    #: а сказанное на точке ему не предназначено. Хранятся ради двух вещей —
    #: померить признак вроде «это чистота» (T166) и разобрать, почему система
    #: промахнулась: предложение (D077) и запись у нас есть, а того, что сказал
    #: человек, не было нигде.
    #:
    #: Пусто — слов не было ВООБЩЕ (разбор голого кадра) либо запись начата до
    #: T183. Различаются эти два случая источником записи: у первого он `photo`.
    words: str = ""
    suggested_code: str = ""
    suggested_level: str = ""
    suggested_zone: str = ""
    suggested_confidence: float | None = None
    #: Температура на фото термометра, °C (#836): прочитана моделью и подтверждена
    #: или исправлена аудитором. Пусто — замера у записи нет. Лежит в блоке
    #: `domain` проверки рядом со словами; на оценку не влияет — класс ставит
    #: человек по порогам методики.
    reading_c: float | None = None


@dataclass(frozen=True)
class InfoAnswer:
    """Заполненное информационное поле проверки: ответ аудитора и его кадры (T179).

    Не путать с `bot.info.InfoField`: там ВОПРОС методики, который ещё только
    предстоит задать, здесь ОТВЕТ, уже лежащий в проверке.

    Кадры хранятся ссылками, как и у записи: в боте это идентификатор телеграма,
    при запуске движка руками — путь. Читает их блок `report`, чтобы построить
    карту «ссылка → файл»; без карты идентификатор уехал бы в движок путём, и на
    месте кадра партнёр увидел бы красную отметку «фотография не приложена».
    """

    code: str
    text: str
    photos: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Inspection:
    """Состояние проверки одного чата.

    Три языка хранятся раздельно и ни один не выведен из другого: аудитор ведёт
    бота по-русски, говорит по-сербски, а отчёт партнёру уходит на английском.
    """

    chat_id: int
    unit: str
    kind: str
    date: str
    report_lang: str
    ui_lang: str
    speech_lang: str
    checklist_version: str
    tenant: str
    city: str = ""
    #: Код чек-листа, по которому идёт проверка (волна 3). До неё чек-лист был
    #: один, и проверки без кода — это он.
    checklist_code: str = DEFAULT_CHECKLIST_CODE
    partner: str = ""
    contact: str = ""
    auditor: str = ""
    findings: list[Finding] = field(default_factory=list)
    #: Информационная часть: код пункта → ответ аудитора с кадрами (T158, T179).
    #: На оценку не влияет — движок считает процент по `findings`, — но
    #: печатается партнёру и читается письмом (срок плана действий).
    info: dict[str, InfoAnswer] = field(default_factory=dict)
    #: Личность проверки: случайная метка, которую ставит старт (D392). Память
    #: бота о проверке (`PendingStore`, `MaterialStore`) помнит её рядом с собой
    #: и сбрасывается, когда метка сменилась: проверку мог начать и мини-апп —
    #: другой процесс, до памяти бота ему не дотянуться. Пусто — проверка
    #: начата до D392.
    run_id: str = ""
    started_at: datetime.datetime | None = None
    finished_at: datetime.datetime | None = None
    finding_history: list[dict[str, Any]] = field(default_factory=list)
    measurement_sets: dict[str, Any] = field(default_factory=dict)
    technical_enabled: bool = False
    technical_checks: dict[str, Any] = field(default_factory=dict)
    technical_snapshot: dict[str, Any] | None = None

    def visit_date(self) -> datetime.date | None:
        """Дата обхода датой; нечитаемая строка — `None` (сравнивать не с чем)."""
        try:
            return datetime.date.fromisoformat(self.date)
        except ValueError:
            return None

    def finding(self, n: int) -> Finding | None:
        return next((f for f in self.findings if f.n == n), None)


@dataclass(frozen=True)
class ZoneScore:
    """Итог по одной зоне: сколько записей и сколько от доли осталось."""

    code: str
    name_texts: LangTexts
    share: float
    counts: dict[str, int]
    loss: float
    left: float | None
    zeroed: bool
    scored: bool = True

    def name(self, lang: str) -> str:
        return pick_lang(self, "name", lang)


@dataclass(frozen=True)
class ProcessScore:
    """Итог по одному процессу (блоку методики): записи по уровням и вклад в потерю.

    `loss` — доля процесса в вычете итога (D120/D121, D507), в той же шкале, что
    и `ZoneScore.loss`; по всем процессам проверки они складываются в
    `Score.deductions`. `scored` ложно у процесса, где методика нарушений не
    предусматривает: он не «чистый», а «нечему быть нарушением».
    """

    code: str
    name_texts: LangTexts
    scored: bool
    d1: int
    d2: int
    d3: int
    loss: float
    weight: float = 0
    score: float | None = None
    zeroed: bool = False

    def name(self, lang: str) -> str:
        return pick_lang(self, "name", lang)


@dataclass(frozen=True)
class Score:
    """Оценка проверки — целиком из `audit.py score`, ни одной цифры своей."""

    pct: float
    grade: str
    label_texts: LangTexts
    counts: dict[str, int]
    deductions: float
    by_zone: dict[str, ZoneScore]
    #: Разбивка по процессам из ответа движка (`by_process`), D507. Ключ — код
    #: процесса, как у движка. По умолчанию пусто, чтобы тот, кто собирает
    #: оценку руками, не обязан был её знать.
    by_process: dict[str, ProcessScore] = field(default_factory=dict)
    scoring_model: str = ""

    def label(self, lang: str) -> str:
        return pick_lang(self, "label", lang)
