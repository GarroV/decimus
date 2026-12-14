#!/usr/bin/env python3
"""Движок проверки пиццерии: чек-лист, фиксация нарушений, расчёт оценки.

Использование (все команды печатают результат в stdout):

  audit.py index [--zone CODE] [--process NAME] [--q ТЕКСТ]
        компактный список вопросов чек-листа (id, вопрос, доступные D, зоны, срок)
  audit.py detail PRD01,FSB05
        полные критерии D1/D2/D3 по указанным вопросам
  audit.py zones
        список физических зон с долями
  audit.py kinds
        виды проверки: код и слово на каждом языке печати
  audit.py init --unit "..." [--city ...] [--partner ...] [--auditor ...] [--kind planned|repeat|unscheduled] [--date ...] [--lang ru|en]
        создать новую проверку (inspection.json в текущей папке). Вид проверки
        задаётся КОДОМ (--kind); словом (--type) — только для проверок,
        заведённых до T177, и на другой язык такое слово не переводится
  audit.py meta [--unit ...] [--city ...] [--partner ...] [--auditor ...] [--kind ...] [--date ...] [--lang ...]
        поправить шапку уже начатой проверки, не трогая зафиксированные записи
  audit.py add --qid PRD01 --level D2 --zone fridge [--photo путь] [--comment "..."] [--evidence "..."] [--repeat]
        зафиксировать нарушение (можно повторять одно и то же qid в разных зонах).
        --photo можно указать несколько раз или через запятую — все ракурсы одного
        нарушения идут в одну запись
  audit.py edit --n N [--qid PRD01] [--level D2] [--zone fridge] [--evidence "..."] [--comment "..."] [--repeat|--no-repeat]
        поправить уже зафиксированное нарушение #N. Синонимы из контракта блока:
        --code = --qid, --text = --evidence. Меняются только переданные поля
  audit.py photo N --add путь1,путь2 [--clear] [--remove путь]
        доснять фото к уже зафиксированному нарушению #N; --remove снимает один
        кадр (последний не снимается)
  audit.py drop N            удалить нарушение по номеру
  audit.py info --qid INF01 --text "..." [--photo путь] [--clear-photos]
        заполнить информационный пункт (сильные стороны, зоны роста и т.п.).
        --photo можно указать несколько раз или через запятую; без него прежние
        кадры поля остаются на месте, снимает их --clear-photos
  audit.py list              показать зафиксированное
  audit.py score             посчитать процент, букву и разбивку (JSON)

Файлы данных лежат рядом со скриптом в ../data и правятся вручную:
  checklist.csv  — вопросы (одна строка = один вопрос, добавлять/удалять свободно)
  criteria.md    — критерии D1/D2/D3 по вопросам
  zones.csv      — физические зоны и их доли в 100%
  scoring.json   — ставки вычетов и матрица букв
"""
import argparse, csv, json, os, re, sys, tempfile, time
from contextlib import contextmanager
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, os.pardir, "data")
STATE = os.environ.get("INSPECTION_FILE", "inspection.json")

# Доли зон обязаны давать 100%: на них строится вся разбивка оценки.
ZONE_SHARE_TOTAL = 100.0
# Допуск на десятичное округление: равный дележ на 3, 7 или 11 зон не даёт
# ровно 100 (manage.py пишет 100/N с четырьмя знаками — остаток 0.0001).
# Половина сотой доли процента — уже не представление числа, а правка данных:
# сумма 99.99 из задачи T103 обязана быть замеченной, а не прощённой.
ZONE_SHARE_TOLERANCE = 0.005


def active_dir():
    """Где лежит рабочая копия чек-листа. Приоритет: $CHECKLIST_DIR, ./checklist_data, файлы плагина."""
    for d in (os.environ.get("CHECKLIST_DIR"), os.path.join(os.getcwd(), "checklist_data")):
        if d and os.path.isdir(d) and os.path.exists(os.path.join(d, "checklist.csv")):
            return d
    return os.path.normpath(DATA)


def data_path(name):
    d = active_dir()
    p = os.path.join(d, name)
    if os.path.exists(p):
        return p
    return os.path.normpath(os.path.join(DATA, name))


#: Строка методики, которую движок пропускает намеренно: `id` начинается с
#: решётки. Так в `checklist.csv` оставляют пометки — «набор иллюстративный»,
#: «дальше пошёл склад». Правило живёт в одной функции на весь движок: своя
#: трактовка у `manage.py validate` уже разошлась с этой и объявляла
#: комментарий сломанной строкой (T168).
COMMENT_PREFIX = "#"


def is_comment_row(qid):
    """Строка-комментарий чек-листа: `id` начинается с решётки."""
    return str(qid or "").strip().startswith(COMMENT_PREFIX)


#: Роли пункта в письме и отчёте (D663): колонка `letter_role` чек-листа. Пусто —
#: пункт в письмо не идёт. Тексты и порядок блоков — `engine/report.py`.
LETTER_ROLES = ("strengths", "growth")


def resolve_text(field, lang, *rows):
    """Текст методики `<field>_<lang>` — ОДНО правило отката на весь движок (#1619).

    `rows` идут по убыванию приоритета: строка из издания самой проверки, затем та же
    строка (по КОДУ, не по формулировке) из действующего издания этого чек-листа. Порядок:
    нужный язык — в обеих; не нашёлся — английский — в обеих; и в самом конце базовый, чтобы
    отчёт не остался без слов. Пустая строка и отсутствующая колонка — одно и то же.
    """
    for code in dict.fromkeys((lang, FALLBACK_LANG, BASE_LANG)):
        for row in rows:
            value = str((row or {}).get(f"{field}_{code}") or "").strip()
            if value:
                return value
    return ""


def fill_texts(own, fields, fallback=None):
    """Копия строки с заполненным `<поле>_<язык>` на каждом языке печати (`resolve_text`).

    `fallback` — та же строка из действующего издания или `None`. Исходная строка не
    меняется: заполненное — для печати, а не для записи обратно в файлы методики.
    """
    out = dict(own)
    for field in fields:
        for lang in LANGS:
            out[f"{field}_{lang}"] = resolve_text(field, lang, own, fallback)
    return out


def fallback_dir():
    """Каталог действующего издания того же чек-листа — или `None`, если искать негде или незачем."""
    raw = (os.environ.get(FALLBACK_DIR_VAR) or "").strip()
    if not raw or not os.path.isdir(raw):
        return None
    if os.path.realpath(raw) == os.path.realpath(active_dir()):
        return None
    return raw


def fallback_rows(name, key):
    """Строки файла `name` действующего издания по коду `key`. Нет файла или он битый — пусто."""
    root = fallback_dir()
    path = os.path.join(root, name) if root else ""
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            return {(r.get(key) or "").strip(): r for r in csv.DictReader(f)}
    except (OSError, csv.Error, UnicodeDecodeError):
        return {}


def fallback_cfg():
    """`scoring.json` действующего издания. Нет файла или он битый — пусто."""
    root = fallback_dir()
    path = os.path.join(root, "scoring.json") if root else ""
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def rule_key(rule):
    """Правило буквы связывается с тем же правилом другого издания буквой и условием."""
    return (rule.get("grade"), json.dumps(rule.get("if") or {}, sort_keys=True))


def fill_cfg_texts(cfg):
    """Копия `scoring.json` с подписью оценки и словом срока «немедленно» на каждом языке печати."""
    other = fallback_cfg()
    out = dict(cfg)
    grades = dict(cfg.get("grades") or {})
    other_grades = other.get("grades") or {}
    other_rules = {rule_key(r): r for r in other_grades.get("rules") or []}
    grades["rules"] = [fill_texts(r, ("label",), other_rules.get(rule_key(r)))
                       for r in grades.get("rules") or []]
    if "fallback" in grades:
        grades["fallback"] = fill_texts(grades["fallback"], ("label",), other_grades.get("fallback"))
    out["grades"] = grades
    if "deadlines" in cfg:
        out["deadlines"] = fill_texts(cfg["deadlines"], ("d3_note",), other.get("deadlines"))
    return out


def load_checklist(as_file=False):
    """Вопросы чек-листа. Дубль id и нечитаемый срок устранения — отказ, не подмена.

    Раньше дубль id пропускался с предупреждением в sys.stderr, которое никто
    не читает, — в отчёт молча попадал не тот вопрос (пункты связываются
    кодами, а не формулировками). А нечисловой срок устранения (days) молча
    становился 0, и report.py печатает при нулевом сроке «немедленно» —
    партнёр получал предписание устранить рядовое нарушение сегодня же.
    Молчаливой нормализации здесь быть не может (задача T106).

    Пустая клетка days остаётся нулём и отказа не вызывает: это осознанное
    решение — manage.py add без --days пишет в CSV именно пустоту, и запрет
    сломал бы штатное заведение пункта.

    Тексты процесса и вопроса приходят заполненными на каждый язык печати (`fill_texts`):
    нет перевода в издании проверки — берётся из действующего издания по коду пункта, затем
    английский. `as_file=True` отдаёт строки как в файле — так читает тот, кто их потом пишет.
    """
    path = data_path("checklist.csv")
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    seen = {}
    out = []
    for n, r in enumerate(rows, start=2):
        qid = (r.get("id") or "").strip()
        if not qid or is_comment_row(qid):
            continue
        if qid in seen:
            sys.exit(
                f"Дубль id в чек-листе: «{qid}» встречается в строках {seen[qid]} и {n}. "
                f"Файл: {path}. Пункты связываются кодами, а не формулировками: две строки "
                f"с одним кодом означают, что в отчёт попадёт не тот вопрос. Оставьте одну "
                f"строку или смените код."
            )
        seen[qid] = n
        r["id"] = qid
        r["levels"] = [x for x in re.split(r"[;,]", r.get("levels", "")) if x.strip()]
        r["levels"] = [x.strip().upper() for x in r["levels"]]
        r["zones"] = [z.strip() for z in (r.get("zones") or "").split(",") if z.strip()]
        raw_days = (r.get("days") or "").strip()
        if not raw_days:
            r["days"] = 0
        else:
            try:
                r["days"] = int(float(raw_days))
            except (ValueError, TypeError):
                sys.exit(
                    f"Срок устранения не число: у пункта «{qid}» в колонке days стоит "
                    f"«{raw_days}». Файл: {path}, строка {n}. Поставьте целое число дней — "
                    f"иначе срок в предписании партнёру превращается в «немедленно», и "
                    f"рядовое нарушение выглядит критическим."
                )
        r["kind"] = (r.get("kind") or "violation").strip()
        role = (r.get("letter_role") or "").strip().lower()
        if role not in ("", *LETTER_ROLES):
            sys.exit(
                f"Неизвестная роль в письме: у пункта «{qid}» в колонке letter_role стоит "
                f"«{role}». Файл: {path}, строка {n}. Допустимо: {', '.join(LETTER_ROLES)} "
                f"или пусто. Опечатка здесь молча убрала бы блок из письма партнёру"
            )
        r["letter_role"] = role
        out.append(r)
    if as_file:
        return out
    other = fallback_rows("checklist.csv", "id")
    return [fill_texts(r, ("process", "question"), other.get(r["id"])) for r in out]


def load_zones(as_file=False):
    """Физические зоны и их доли. Сумма долей обязана сходиться к 100%.

    Раньше несходящаяся сумма молча переписывала ВСЕ доли на равные (100/N).
    Пока десять зон весят по 10%, подмена незаметна; на неравных долях
    (кухня тяжелее фасада) первое же округление превращало методику в другую,
    и отчёт уходил партнёру посчитанным не по той. Молчаливой нормализации
    здесь быть не может: расхождение — отказ с причиной (задача T103).
    """
    path = data_path("zones.csv")
    with open(path, encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if (r.get("code") or "").strip()]
    for r in rows:
        code = r["code"]
        raw = (r.get("share_pct") or "").strip()
        if not raw:
            sys.exit(
                f"Доля зоны не заполнена: у зоны «{code}» пусто в колонке share_pct. "
                f"Файл: {path}. Доли зон складываются в 100% и задают вес зоны в оценке — "
                f"без числа зона молча теряет вес."
            )
        try:
            r["share_pct"] = float(raw)
        except ValueError:
            sys.exit(
                f"Доля зоны не число: у зоны «{code}» в колонке share_pct стоит «{raw}». "
                f"Файл: {path}. Доли зон складываются в 100% и задают вес зоны в оценке — "
                f"без числа зона молча теряет вес."
            )
    total = sum(r["share_pct"] for r in rows)
    if rows and abs(total - ZONE_SHARE_TOTAL) > ZONE_SHARE_TOLERANCE:
        sys.exit(
            f"Доли зон не сходятся: сумма share_pct = {total:g}%, "
            f"ожидается {ZONE_SHARE_TOTAL:g}%. Файл: {path}. "
            f"Поправьте колонку share_pct — считать оценку по такой методике нельзя."
        )
    if as_file:
        return rows
    other = fallback_rows("zones.csv", "code")
    return [fill_texts(r, ("name",), other.get(r["code"].strip())) for r in rows]


def load_cfg(as_file=False):
    with open(data_path("scoring.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    return cfg if as_file else fill_cfg_texts(cfg)


def zone_codes(cl_row, zones):
    if cl_row["zones"] == ["*"] or not cl_row["zones"]:
        return [z["code"] for z in zones]
    return cl_row["zones"]


def load_state():
    if not os.path.exists(STATE):
        sys.exit(f"Проверка не начата: файла {STATE} нет. Сначала audit.py init --unit \"...\"")
    with open(STATE, encoding="utf-8") as f:
        return raise_seq(json.load(f))


def raise_seq(st):
    """Счётчик номеров выводится при чтении состояния — из ВЫДАННЫХ номеров (T295).

    Номер записи аудитор называет вслух, и он уходит партнёру в письме, поэтому
    нумерация сквозная: снятая запись уносит свой номер с собой. Счётчик `seq`
    завёл `init` (T013), но в файлах старшего поколения его нет вовсе, и там
    номер выводился из максимума ЖИВЫХ записей — а `drop` этот максимум уносит.
    Проверка с записями 1-3 после снятия третьей выдавала следующей снова #3,
    и ссылка «нарушение #3» вела на другое нарушение; снятие всех записей
    возвращало нумерацию к #1.

    Поэтому счётчик поднимается один раз, при чтении: он не меньше любого уже
    выданного номера. С первой же записи состояния выведенное значение уезжает
    в файл, и дальше счётчик только растёт.
    """
    issued = [int(f["n"]) for f in st.get("findings") or []]
    st["seq"] = max([int(st.get("seq") or 0), *issued])
    return st


def state_dir():
    return os.path.dirname(os.path.abspath(STATE)) or "."


def save_state(st):
    """Атомарная запись: сначала временный файл рядом, потом os.replace.

    Решение D007 — состояние живёт в файле, значит альбом из нескольких кадров
    пишется параллельно. Запись поверх файла оставляла обрезанный JSON.
    """
    d = state_dir()
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".inspection-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, STATE)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _lock_exclusive(fh):
    """Взять исключительную блокировку без ожидания. False — занято."""
    try:
        import fcntl
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False
    except ImportError:
        import msvcrt
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False


def _unlock(fh):
    try:
        import fcntl
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except ImportError:
        import msvcrt
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass


LOCK_TIMEOUT_SEC = 30.0


@contextmanager
def state_lock():
    """Блокировка на проверку: один файл состояния — один пишущий процесс.

    Читающие команды блокировку не берут — им хватает атомарности замены файла.
    """
    d = state_dir()
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, os.path.basename(STATE) + ".lock")
    fh = open(path, "a+")
    try:
        deadline = time.time() + LOCK_TIMEOUT_SEC
        while not _lock_exclusive(fh):
            if time.time() > deadline:
                sys.exit(f"Состояние {STATE} занято другим процессом дольше "
                         f"{LOCK_TIMEOUT_SEC:g} с — запись отменена")
            time.sleep(0.01)
        try:
            yield
        finally:
            _unlock(fh)
    finally:
        fh.close()


def cmd_index(a):
    zones = {z["code"]: z for z in load_zones()}
    rows = load_checklist()
    for r in rows:
        if r["kind"] != "violation":
            continue
        if a.zone and a.zone not in zone_codes(r, list(zones.values())):
            continue
        if a.process and a.process.lower() not in r["process_ru"].lower():
            continue
        if a.q and a.q.lower() not in (r["question_ru"] + r["question_en"]).lower():
            continue
        zl = "все зоны" if (r["zones"] == ["*"] or not r["zones"]) else ",".join(r["zones"])
        print(f"{r['id']} | {r['process_ru']} | {r['question_ru']} | {'/'.join(r['levels'])} | {zl} | {r['days']}д")


def criteria_text(block, lang):
    """Select an edition's localized criteria; legacy unlabelled sections stay intact."""
    localized = dict(re.findall(
        r"(?:^|\n)### ([a-z][a-z0-9-]*)\s*\n(.*?)(?=\n### [a-z][a-z0-9-]*\s*\n|\Z)",
        block, re.S,
    ))
    if not localized:
        return block.strip()
    return next((localized[key].strip() for key in (lang, "en", BASE_LANG)
                 if localized.get(key, "").strip()), "")


def cmd_detail(a):
    ids = [x.strip().upper() for x in re.split(r"[,\s]+", a.ids) if x.strip()]
    text = open(data_path("criteria.md"), encoding="utf-8").read()
    blocks = dict(re.findall(r"\n## (\S+)\n(.*?)(?=\n## |\Z)", text, re.S))
    cl = {r["id"]: r for r in load_checklist()}
    for i in ids:
        r = cl.get(i)
        if not r:
            print(f"\n## {i}\nнет такого вопроса в чек-листе")
            continue
        zl = "все зоны" if (r["zones"] == ["*"] or not r["zones"]) else ",".join(r["zones"])
        print(f"\n## {i} [{'/'.join(r['levels'])}] зоны: {zl}, срок {r['days']}д")
        lang = getattr(a, "lang", None) or BASE_LANG
        print(text_in(r, "question", lang))
        print(criteria_text(blocks.get(i, "(критерии не заданы)"), lang))


def cmd_zones(a):
    for z in load_zones():
        print(f"{z['code']} | {z['name_ru']} | {z['name_en']} | {z['share_pct']:g}%")


def cmd_kinds(a):
    """Виды проверки: код и слово на каждом языке печати."""
    for code, titles in INSPECTION_KINDS.items():
        words = " | ".join(f"{lang}={title}" for lang, title in titles.items())
        print(f"{code} | {words}")


#: Языки печати отчёта и письма. Движок не импортирует `src` по контракту слоёв
#: и держит свою копию `src/domain/models.py: REPORT_LANGS`; равенство двух копий
#: проверяет `tests/test_lang_catalogs_complete.py`.
LANGS = ("ru", "en", "tr")
#: Язык обязательных колонок методики (`question_ru`, `name_ru`) — копия
#: `src/domain/models.py: BASE_LANG`, сверяется тем же тестом.
BASE_LANG = "ru"
#: Язык, на который откатывается текст методики, если на нужном его нет нигде (#1619):
#: свой язык → английский → базовый.
FALLBACK_LANG = "en"
#: Каталог ДЕЙСТВУЮЩЕГО (опубликованного) издания того же чек-листа: там ищется перевод,
#: которого нет в издании самой проверки. Не задан или не открывается — искать негде.
FALLBACK_DIR_VAR = "CHECKLIST_FALLBACK_DIR"
META_FIELDS = ("unit", "city", "partner", "contact", "auditor", "kind", "type", "date", "lang")

#: Вид проверки: код — сущность, слово — перевод (T152, T177).
#:
#: Слово подставляется ПРИ ПЕЧАТИ и по языку печати. Раньше оно записывалось в
#: проверку при её заведении — по языку отчёта, выбранному тогда, — и письмо на
#: другом языке переводить было нечем: движок сопоставлял строки таблицей
#: `TYPE_EN` и молча возвращал исходник, если строка не совпала. За одним видом
#: оказывалось закреплено два разных английских слова, и одно уходило партнёру.
#:
#: **Почему таблица в коде, а не в данных методики.** `data/` — методика
#: управляющей компании: она лежит вне git (D002), приезжает на каждую машину
#: отдельно и версионируется целиком отпечатком (D050). Вида проверки там нет и
#: быть не должно — его не знают ни чек-лист, ни зоны, ни ставки, ни критерии, —
#: а положить его туда значило бы: на свежей копии письмо не собрать вовсе,
#: таблицу не увидеть ни в ревью, ни в тесте, на каждой машине она своя, и
#: переименование английского слова издавало бы новую версию МЕТОДИКИ, по
#: которой проверка якобы посчитана. Ничего из этого к виду проверки отношения
#: не имеет, поэтому — код.
#:
#: Тот же перечень ведёт предметная область (`src/domain/kinds.py`): движок не
#: импортирует `src` по контракту слоёв, поэтому таблица здесь своя. Дубль
#: держит честным тест `test_engine_kind_code.py`, а команда `kinds` — его
#: единственный способ прочитать эту таблицу, не импортируя движок.
INSPECTION_KINDS = {
    "planned": {"ru": "Плановая", "en": "Planned", "tr": "Planlı"},
    "repeat": {"ru": "Повторная", "en": "Repeat", "tr": "Tekrar"},
    "unscheduled": {"ru": "Внеплановая", "en": "Unscheduled", "tr": "Plansız"},
}
DEFAULT_KIND = "planned"


def clean_unit(v):
    v = (v or "").strip()
    if not v:
        sys.exit('Не указана пиццерия: нужен --unit "Белград-1"')
    return v


def clean_date(v):
    v = (v or "").strip()
    try:
        return date.fromisoformat(v).isoformat()
    except (ValueError, TypeError):
        sys.exit(f"Дата «{v}» не в формате ISO. Нужен ГГГГ-ММ-ДД, например 2026-08-21")


def text_in(row, field, lang):
    """Текст `<field>_<язык>` строки; нет колонки или пусто — en, затем ru."""
    for code in (lang, FALLBACK_LANG, "ru"):
        value = row.get(f"{field}_{code}")
        if value:
            return value
    return ""


def lang_fields(field, getter):
    """Поля `<field>_<язык>` на каждый язык печати: `{"name_ru": …, "name_en": …}`.

    Ответ движка (`score --json`) несёт текст на каждом языке сразу; набор
    языков берётся из `LANGS`, а не перечисляется по месту.
    """
    return {f"{field}_{lang}": getter(lang) for lang in LANGS}


def clean_lang(v):
    v = (v or "").strip().lower()
    if v not in LANGS:
        sys.exit(f"Язык «{v}» не поддерживается. Доступны: {', '.join(LANGS)}")
    return v


def clean_kind(v):
    v = (v or "").strip().lower()
    if v not in INSPECTION_KINDS:
        sys.exit(f"Вид проверки «{v}» неизвестен. Вид связывается кодом, а не формулировкой; "
                 f"известные коды: {', '.join(INSPECTION_KINDS)}")
    return v


def kind_title(code, lang):
    """Вид проверки словом на языке ПЕЧАТИ. Язык — параметр, а не константа.

    Незнакомый код и незаведённый язык — отказ, а не откат на русский: русское
    слово в шапке английского письма заметил бы партнёр, а не мы.
    """
    titles = INSPECTION_KINDS.get(code)
    if titles is None:
        sys.exit(f"Вид проверки «{code}» в шапке проверки неизвестен. Известные коды: "
                 f"{', '.join(INSPECTION_KINDS)}. Файл: {os.path.abspath(STATE)}")
    title = titles.get(lang)
    if title is None:
        sys.exit(f"Вид проверки «{code}» не заведён на языке «{lang}». "
                 f"Доступны: {', '.join(titles)}")
    return title


def kind_fields(kind, type_word, default=None):
    """Поля вида проверки для шапки: либо код (`kind`), либо старое слово (`type`).

    Вид проверки — один факт, и хранится он в одном поле. Оба сразу означали бы,
    что движку решать, которое из них правда; правда одна и она у вызывающего,
    поэтому здесь отказ. `None` — «поле не названо, не трогаем».
    """
    if kind is not None and type_word is not None:
        sys.exit("--kind и --type указаны вместе: вид проверки — это один факт. "
                 "--kind задаёт код (по нему вид переводится при печати), --type остался "
                 "для проверок, заведённых словом; оставьте один")
    if kind is not None:
        return {"kind": clean_kind(kind), "type": ""}
    if type_word is not None:
        return {"kind": "", "type": type_word}
    return None if default is None else {"kind": default, "type": ""}


def inspection_date(st):
    """Дата проверки из шапки. От неё считается КАЖДЫЙ срок устранения.

    Раньше срок считался в `try/except Exception: pass`: нечитаемая дата
    оставляла `due` пустым по всем нарушениям, и молча. Дальше `report.py`
    подставлял вместо пропавшего срока «немедленно», а в письме срок плана
    действий превращался в `___` — партнёр получал предписание устранить
    рядовую D1 сегодня же. «Сроки устранения напечатаны в PDF» — объявленный
    пункт готовности MVP, поэтому здесь отказ, а не подстановка (задача T106).

    `init` и `meta` дату валидируют, но состояние — обычный JSON на диске:
    проверки, начатые до появления валидации шапки (T014), и файлы, поправленные
    руками, приходят сюда какими есть.
    """
    raw = (st.get("meta") or {}).get("date")
    try:
        return date.fromisoformat(str(raw))
    except (ValueError, TypeError):
        sys.exit(
            f"Дата проверки в шапке не читается: «{raw}». Нужен ISO-формат "
            f"ГГГГ-ММ-ДД, например 2026-08-21. Файл: {os.path.abspath(STATE)}. "
            f"От этой даты считаются все сроки устранения — без неё в предписании "
            f"партнёру каждое нарушение получит «немедленно». "
            f"Поправьте шапку: audit.py meta --date ГГГГ-ММ-ДД"
        )


def cmd_init(a):
    st = {"meta": {"unit": clean_unit(a.unit), "city": a.city or "", "partner": a.partner or "",
                   "contact": a.contact or "",
                   "auditor": a.auditor or "",
                   **kind_fields(a.kind, a.type, default=DEFAULT_KIND),
                   "date": clean_date(a.date or date.today().isoformat()),
                   "lang": clean_lang(a.lang or "ru")},
          "findings": [], "info": {}, "seq": 0}
    save_state(st)
    print(json.dumps(st["meta"], ensure_ascii=False))


def cmd_meta(a):
    """Правка шапки уже начатой проверки: меняются только переданные поля."""
    st = load_state()
    given = {k: getattr(a, k) for k in META_FIELDS if getattr(a, k) is not None}
    if not given:
        sys.exit("Нечего менять: укажите хотя бы одно из "
                 + ", ".join(f"--{k}" for k in META_FIELDS))
    if "unit" in given:
        given["unit"] = clean_unit(given["unit"])
    if "date" in given:
        given["date"] = clean_date(given["date"])
    if "lang" in given:
        given["lang"] = clean_lang(given["lang"])
    # Вид проверки — одно поле на один факт: назвали код, значит старое слово
    # рядом с ним не остаётся, и наоборот. Иначе после правки в шапке лежали бы
    # оба, и что из них печатать, решал бы порядок проверок в коде.
    pair = kind_fields(given.pop("kind", None), given.pop("type", None))
    if pair:
        given.update(pair)
    st["meta"].update(given)
    save_state(st)
    print(json.dumps(st["meta"], ensure_ascii=False))


def split_photos(vals):
    """--photo можно указать несколько раз и/или через запятую."""
    out = []
    for v in (vals or []):
        for x in str(v).split(","):
            x = x.strip()
            if x and x not in out:
                out.append(x)
    return out


def photos_of(f):
    """Список фото у нарушения. Поддерживает и старое поле photo (одна строка)."""
    if f.get("photos"):
        return [x for x in f["photos"] if x]
    return [f["photo"]] if f.get("photo") else []


def zone_refusal(qid, zone, allowed):
    """Отказ на паре «пункт + зона», которой методика не даёт (T271, #239).

    До задачи такая пара ПРИНИМАЛАСЬ и лишь помечалась `zone_unusual` —
    предупреждением, которое читал только тот, кто смотрел вывод команды.
    Живой прогон владельца показал, чем это кончается: пункт про печь лёг в
    холодный цех, предупреждение проехало мимо, и вычет уехал в отчёт партнёру
    в чужую зону. Гадания в предметной области нет: методика прямо называет, в
    каких зонах пункт бывает, и запись вне этого списка — не «нетипичная», а
    невозможная.

    `score` этой проверки не делает и не менялся: разбивка по зонам считается
    по тому, что записано. Регрессионный якорь на боевых выгрузках остался
    дословным.
    """
    зоны = ", ".join(allowed)
    return (f"Пункт {qid} в зоне {zone} методика не держит. "
            f"Допустимые зоны: {зоны}")


# Рекомендация без нарушения (D201, #375): совет команде у пункта, без вычета
# и срока. Общая заметка (D314) — тот же класс у служебного кода NOTE: совет не
# про пункт, печатается в конце отчёта. Пару «пункт + зона» не занимают.
ADVICE = "R"
NOTE_QID = "NOTE"
# Записи без вычета: пару не занимают и занятыми ею не считаются (#444).
NON_DEDUCTING = {"D0", ADVICE}
VIOLATION_LEVELS_SET = {"D1", "D2", "D3"}


def check_level(qid, lvl, r, evidence):
    """Класс годится пункту. У рекомендации свои правила: пункт-нарушение или NOTE, текст обязателен."""
    if lvl == ADVICE:
        if qid != NOTE_QID and not (set(r["levels"]) & VIOLATION_LEVELS_SET):
            sys.exit(f"Рекомендация пишется к пункту-нарушению, у {qid} нарушений нет")
        if not (evidence or "").strip():
            sys.exit("У рекомендации нет текста: напишите, что сделать")
        return
    if qid == NOTE_QID:
        sys.exit(f"{NOTE_QID} — общая заметка, только класс {ADVICE}")
    if lvl not in r["levels"]:
        sys.exit(f"У вопроса {qid} нет уровня {lvl}. Доступны: {'/'.join(r['levels'])}")


def cmd_add(a):
    cl = {r["id"]: r for r in load_checklist()}
    zones = load_zones()
    zc = {z["code"] for z in zones}
    qid = a.qid.strip().upper()
    if qid not in cl and qid != NOTE_QID:
        sys.exit(f"Нет вопроса {qid} в чек-листе")
    r = cl.get(qid, {"levels": [], "question_ru": ""})
    lvl = a.level.strip().upper()
    check_level(qid, lvl, r, a.evidence)
    if a.zone not in zc:
        sys.exit(f"Нет зоны {a.zone}. Доступны: {', '.join(sorted(zc))}")
    # У общей заметки пункта нет — зона любая, она только подсказка, где это видели.
    allowed = sorted(zc) if qid == NOTE_QID else zone_codes(r, zones)
    # Зону, которую назвал человек, движок принимает (D206: зона — там, где
    # продукт). Отказ остаётся для зоны, выведенной машиной (T271): там он и
    # ловил пункт про печь, уехавший в холодный цех.
    unusual = a.zone not in allowed
    if unusual and not a.zone_by_person:
        sys.exit(zone_refusal(qid, a.zone, allowed))
    st = load_state()
    check_pair_free(st, qid, a.zone, lvl)
    # Счётчик сквозной: номера аудитор называет вслух, переиспользовать нельзя.
    # Максимум живых записей здесь не годится — `drop` его уносит; счётчик уже
    # поднят до максимума выданных номеров при чтении состояния (T295).
    n = int(st["seq"]) + 1
    st["seq"] = n
    # Повтор ставит ЧЕЛОВЕК. Движок считает одну проверку и истории точки не
    # видит: догадаться, что нарушение было и в прошлый раз, он не может, а
    # угадывать цену нельзя. Подсказать повтор — дело поверхности, у которой
    # история есть; фиксирует его аудитор (D191, CLAUDE.md).
    f = {"n": n, "qid": qid, "level": lvl, "zone": a.zone, "photos": split_photos(a.photo),
         "comment": a.comment or "", "evidence": a.evidence or "",
         "repeat": bool(getattr(a, "repeat", False))}
    if unusual:
        f["zone_unusual"] = True
    st["findings"].append(f)
    save_state(st)
    ph = f"  [фото: {len(f['photos'])}]" if f["photos"] else ""
    print(f"#{n} {qid} {lvl} / {a.zone}: {r['question_ru'][:90]}{ph}")


def find_by_n(st, n):
    for f in st["findings"]:
        if f["n"] == n:
            return f
    return None


def known_numbers(st):
    return ", ".join(f"#{f['n']}" for f in st["findings"]) or "ни одной записи"


def check_pair_free(st, qid, zone, level, skip_n=None):
    """Пара «пункт + зона» уникальна: один и тот же пункт в одной зоне — одно нарушение.

    Запись уровня D0 пару не занимает и занятой ею не считается (#444): вычета у
    неё нет, а уникальность нужна против двойного вычета. Два аппарата одного
    пункта в одной зоне (INF10: морозильник после линии начинки в горячем цехе)
    — две записи, в отчёте отдельными строками. Временная мера до карточки
    пиццерии (#446).
    """
    if level in NON_DEDUCTING:
        return
    for f in st["findings"]:
        if f["level"] in NON_DEDUCTING:
            continue
        if f["n"] != skip_n and f["qid"] == qid and f["zone"] == zone:
            sys.exit(f"{qid} в зоне {zone} уже зафиксировано — запись #{f['n']}. "
                     f"Доснимите фото (audit.py photo {f['n']} --add ...) "
                     f"или поправьте её (audit.py edit --n {f['n']} ...)")


def cmd_edit(a):
    st = load_state()
    f = find_by_n(st, a.n)
    if f is None:
        sys.exit(f"Нарушения #{a.n} нет. Есть: {known_numbers(st)}")
    changed = [k for k, v in (("qid", a.qid), ("level", a.level), ("zone", a.zone),
                              ("evidence", a.evidence), ("comment", a.comment),
                              ("repeat", getattr(a, "repeat", None))) if v is not None]
    if not changed:
        sys.exit("Нечего менять: укажите хотя бы одно из "
                 "--qid/--level/--zone/--evidence/--comment/--repeat")
    cl = {r["id"]: r for r in load_checklist()}
    zones = load_zones()
    zc = {z["code"] for z in zones}
    qid = (a.qid if a.qid is not None else f["qid"]).strip().upper()
    lvl = (a.level if a.level is not None else f["level"]).strip().upper()
    zone = (a.zone if a.zone is not None else f["zone"]).strip()
    if qid not in cl and qid != NOTE_QID:
        sys.exit(f"Нет вопроса {qid} в чек-листе")
    r = cl.get(qid, {"levels": [], "question_ru": ""})
    # Совет и нарушение — разная цена: правка класса не превращает одно в
    # другое молча. Передумал — удалить запись и записать заново.
    if (lvl == ADVICE) != (f["level"] == ADVICE):
        sys.exit(f"Запись #{f['n']}: рекомендацию и нарушение правкой класса не поменять — "
                 "удалите запись и запишите заново")
    check_level(qid, lvl, r, a.evidence if a.evidence is not None else f.get("evidence"))
    if zone not in zc:
        sys.exit(f"Нет зоны {zone}. Доступны: {', '.join(sorted(zc))}")
    allowed = sorted(zc) if qid == NOTE_QID else zone_codes(r, zones)
    unusual = zone not in allowed
    # Зону оставили прежней, а она уже стояла нетипичной по слову человека —
    # правка класса или текста не обязана её заново подтверждать (D206).
    kept = a.zone is None and qid == f["qid"] and bool(f.get("zone_unusual"))
    if unusual and not (a.zone_by_person or kept):
        sys.exit(zone_refusal(qid, zone, allowed))
    check_pair_free(st, qid, zone, lvl, skip_n=f["n"])
    f["qid"], f["level"], f["zone"] = qid, lvl, zone
    if a.evidence is not None:
        f["evidence"] = a.evidence
    if a.comment is not None:
        f["comment"] = a.comment
    # Пометка повтора — отдельное решение о цене записи (D191), поэтому правка
    # формулировки её не трогает: аудитор поправил слова, а не передумал про
    # повтор. Снять пометку так же обязательно, как поставить: ошибка в ней
    # стоит партнёру денег, и исправлять её переписыванием записи нельзя.
    if getattr(a, "repeat", None) is not None:
        f["repeat"] = bool(a.repeat)
    # Пометка «зона нетипична» — у зоны вне списка пункта, названной человеком
    # (D206). Зона в списке пункта — пометки нет.
    if unusual:
        f["zone_unusual"] = True
    else:
        f.pop("zone_unusual", None)
    save_state(st)
    print(f"#{f['n']} {qid} {lvl} / {zone}: {r['question_ru'][:90]}")


def cmd_photo(a):
    st = load_state()
    hit = [f for f in st["findings"] if f["n"] == a.n]
    if not hit:
        sys.exit(f"Нарушения #{a.n} нет")
    f = hit[0]
    cur = photos_of(f)
    if a.clear:
        cur = []
    # Снять один кадр — под замком этой же команды, а не «прочитать список,
    # собрать остаток, записать»: так два одновременных снятия или снятие
    # рядом с доснятым ботом кадром не возвращают и не теряют чужое (D312).
    # Последний кадр не снимается: записи без фотофиксации нет (D078).
    gone = [x for x in split_photos(a.remove)]
    if gone:
        missing = [x for x in gone if x not in cur]
        if missing:
            sys.exit(f"У нарушения #{a.n} нет кадра {missing[0]}")
        rest = [x for x in cur if x not in gone]
        # У рекомендации кадр по желанию (D201): снять последний можно.
        if not rest and not a.add and f["level"] != ADVICE:
            sys.exit(f"У нарушения #{a.n} это последний кадр: без фотофиксации запись не ведётся")
        cur = rest
    # Существование файла здесь НЕ проверяется намеренно: в боте фотография
    # хранится идентификатором телеграма и скачивается только на сборке отчёта.
    # Пропавший кадр ловится там, где путь резолвится, — задача T043 блока report.
    cur = cur + [x for x in split_photos(a.add) if x not in cur]
    f.pop("photo", None)
    f["photos"] = cur
    save_state(st)
    print(f"#{a.n}: фото — {len(cur)}")


def cmd_drop(a):
    st = load_state()
    before = len(st["findings"])
    st["findings"] = [f for f in st["findings"] if f["n"] != a.n]
    # Удалять нечего — это отказ, а не успех: бот по коду возврата скажет
    # аудитору «удалено», и тот пойдёт дальше с записью, которая осталась.
    if len(st["findings"]) == before:
        sys.exit(f"Нарушения #{a.n} нет")
    save_state(st)
    print("удалено")


def info_field(v):
    """Информационное поле как пара «текст + кадры» (T172).

    До T172 поле хранилось строкой, и места под снимок в этой структуре не было:
    бот кадр принимал и честно говорил аудитору, что в отчёт попадёт только
    текст. Форма стала парой, а строка осталась читаемой — состояние это обычный
    JSON на диске, и проверки, заведённые раньше, приходят какими есть.

    Одна функция на чтение состояния и на печать отчёта, по прецеденту
    `is_comment_row`: разойдись они, поле старой проверки читалось бы в одном
    месте и терялось в другом.
    """
    if isinstance(v, dict):
        return {"text": str(v.get("text") or ""),
                "photos": [str(x) for x in (v.get("photos") or []) if x]}
    return {"text": str(v or ""), "photos": []}


def cmd_info(a):
    """Записать информационное поле: текст и, если он есть, кадр рядом с ним.

    `--photo` не передан — прежние кадры остаются: расшифровку голоса правят
    повторной записью того же поля (D069), и кадр к этой правке отношения не
    имеет. Снять приложенный по ошибке кадр — `--clear-photos`; без неё кадр
    уехал бы партнёру, и снять его было бы нечем.
    """
    if a.photo and a.clear_photos:
        sys.exit("--photo и --clear-photos указаны вместе: непонятно, приложить кадры "
                 "или снять. Оставьте одно")
    st = load_state()
    info = st.setdefault("info", {})
    qid = a.qid.strip().upper()
    shots = split_photos(a.photo)
    if not shots and not a.clear_photos:
        shots = info_field(info.get(qid))["photos"]
    info[qid] = {"text": a.text, "photos": shots}
    save_state(st)
    print("ок")


def cmd_list(a):
    st = load_state()
    cl = {r["id"]: r for r in load_checklist()}
    zn = {z["code"]: z["name_ru"] for z in load_zones()}
    print(json.dumps(st["meta"], ensure_ascii=False))
    for f in st["findings"]:
        q = cl.get(f["qid"], {}).get("question_ru", "?")
        n_ph = len(photos_of(f))
        ph = f" 📷×{n_ph}" if n_ph else ""
        print(f"#{f['n']} {f['level']} | {zn.get(f['zone'], f['zone'])} | {f['qid']} {q[:80]}{ph}")
    for k, v in (st.get("info") or {}).items():
        поле = info_field(v)
        n_ph = len(поле["photos"])
        ph = f" 📷×{n_ph}" if n_ph else ""
        print(f"[инфо] {k}: {поле['text'][:120]}{ph}")


def grade_rule(pct, counts, cfg):
    """Какое правило `grades` дало букву: `(индекс, правило)`.

    Правила проверяются строго по порядку, первое совпадение выигрывает. Не
    подошло ни одно — запасное правило (`fallback`), его индекс -1. Это ЕДИНСТВЕННАЯ
    реализация выбора буквы: `compute` берёт букву отсюда же, а карточка проверки
    объясняет по ней же, почему буква именно такая (D490).
    """
    for index, rule in enumerate(cfg["grades"]["rules"]):
        c = rule["if"]
        if "min_d3" in c and counts["D3"] < c["min_d3"]:
            continue
        if "min_d2" in c and counts["D2"] < c["min_d2"]:
            continue
        if "max_d2" in c and counts["D2"] > c["max_d2"]:
            continue
        if "pct_below" in c and not pct < c["pct_below"]:
            continue
        if "pct_above" in c and not pct > c["pct_above"]:
            continue
        if "pct_at_least" in c and not pct >= c["pct_at_least"]:
            continue
        return index, rule
    return -1, cfg["grades"]["fallback"]


def better_rule_if(fired, cfg):
    """Условие первого «проходного» правила (с порогом процента) с буквой лучше сработавшей — или `None`.

    Нужно, чтобы объяснить «почему не выше»: у B это условие A (нет D2 и балл не
    ниже порога), и карточка сверяет с ним записанные D2 и процент. Цифр здесь
    нет — условие целиком берётся из `scoring.json`.
    """
    if "pct_at_least" not in (fired.get("if") or {}):
        return None
    for rule in cfg["grades"]["rules"]:
        if rule["grade"] < fired["grade"] and "pct_at_least" in rule["if"]:
            return dict(rule["if"])
    return None


def breakdown(items, per_zone, cfg, pct):
    """Расшифровка оценки: от стартовых 100 % до итога, строка за строкой.

    Числа берутся из тех же `items` и `per_zone`, что дали вычеты, — своей
    арифметики ставок здесь нет: вычет строки — сумма `cost` её записей, а
    D3 — потеря зоны, как её посчитал `compute`. `exact` говорит, что строки
    сходятся с итогом (`start - сумма вычетов == pct`); при режиме `zero_total`,
    потолке по зоне или полу процента они не сойдутся, и тогда показывающий
    строки по классам не выводит вовсе.
    """
    levels = {}
    skipped = {}
    for i in items:
        lvl = i["level"]
        if lvl in (ADVICE, "D3") or lvl not in ("D1", "D2"):
            continue
        if not i["counted"]:
            skipped[lvl] = skipped.get(lvl, 0) + 1
            continue
        key = (lvl, bool(i.get("repeat")))
        row = levels.setdefault(key, {"kind": "level", "level": lvl, "repeat": key[1],
                                      "count": 0, "loss": 0.0})
        row["count"] += 1
        row["loss"] += i["cost"]
    lines = []
    for _, row in sorted(levels.items()):
        lines.append({**row, "loss": round(row["loss"], 4)})
    for code, z in per_zone.items():
        if z["zeroed"]:
            lines.append({"kind": "d3_zone", "zone": code,
                          **lang_fields("name", lambda lang, z=z: text_in(z, "name", lang)),
                          "count": z["D3"], "loss": z["loss"]})
    lost = sum(row["loss"] for row in lines)
    exact = (cfg["d3"].get("mode") == "zero_zone_share" and not cfg.get("cap_zone_loss_at_share")
             and round(max(cfg["start_pct"] - lost, cfg.get("floor_pct", 0.0)) + 1e-9, 2) == pct)
    return {"start": cfg["start_pct"], "lines": lines,
            "skipped": dict(sorted(skipped.items())), "total": pct, "exact": exact}


def compute(st, cl_rows, zones, cfg):
    model = cfg.get("scoring_model")
    if model and model != "process_proposal_20261201":
        raise ValueError(f"Unknown scoring_model: {model}")
    inspected = inspection_date(st)
    cl = {r["id"]: r for r in cl_rows}
    zmap = {z["code"]: z for z in zones}
    pen = cfg["penalty"]
    d3cfg = cfg.get("d3", {}) if model else cfg["d3"]
    d3_zones = {f["zone"] for f in st["findings"] if f["level"] == "D3"}
    counts = {"D1": 0, "D2": 0, "D3": 0}
    per_zone = {z["code"]: {**lang_fields("name", lambda lang, z=z: text_in(z, "name", lang)),
                            "share": z["share_pct"], "D1": 0, "D2": 0, "D3": 0,
                            "loss": 0.0, "zeroed": False} for z in zones}
    items = []
    for f in st["findings"]:
        r = cl.get(f["qid"], {})
        lvl = f["level"]
        advice = lvl == ADVICE
        # Рекомендация в счётчики классов не входит: это не нарушение и не замер.
        if not advice:
            counts[lvl] = counts.get(lvl, 0) + 1
        z = per_zone.setdefault(f["zone"], {**lang_fields("name", lambda lang: f["zone"]),
                                            "share": 0.0, "D1": 0, "D2": 0, "D3": 0,
                                            "loss": 0.0, "zeroed": False})
        if not advice:
            z[lvl] = z.get(lvl, 0) + 1
        counted = True
        cost = 0.0
        if advice:
            pass
        elif lvl == "D3":
            z["zeroed"] = True
        else:
            if d3cfg.get("skip_other_violations_in_d3_zone", True) and f["zone"] in d3_zones:
                counted = False
            else:
                cost = float(pen.get(lvl, 0))
                # D191: повтор нарушения предыдущей проверки стоит дороже.
                # Множитель — такая же ставка, как сами вычеты, поэтому живёт
                # в scoring.json; файла без него (проверка, посчитанная старым
                # набором ставок) это правило не касается — там множителя нет,
                # и цена остаётся прежней, а не удваивается молча.
                if f.get("repeat"):
                    cost *= float(cfg.get("repeat_multiplier", 1.0))
        days = 0 if advice else min(r.get("days", 0), cfg["deadlines"]["max_days"].get(lvl, 99))
        due = "" if advice else (inspected + timedelta(days=days)).isoformat()
        items.append({**f, "photos": photos_of(f),
                      **lang_fields("question", lambda lang: r.get(f"question_{lang}", "")),
                      "process_code": r.get("process_code", ""),
                      **lang_fields("process", lambda lang: r.get(f"process_{lang}", "")),
                      **lang_fields("zone_name", lambda lang: zmap.get(f["zone"], {}).get(f"name_{lang}", f["zone"])),
                      "days": days, "due": due, "counted": counted, "cost": cost})

    if model:
        try:
            from process_score import compute as process_compute
        except ModuleNotFoundError:
            from engine.process_score import compute as process_compute
        result = process_compute(items, cl_rows, per_zone, cfg)
        rule_index, grade = grade_rule(result["pct"], result["counts"], cfg)
        return {**result, "meta": st["meta"], "grade": grade["grade"],
                "grade_rule": {"index": rule_index, "if": dict(grade.get("if") or {}),
                               "better_if": better_rule_if(grade, cfg)},
                **lang_fields("grade_label", lambda lang: grade.get(f"label_{lang}", "")),
                "info": {k: info_field(v) for k, v in (st.get("info") or {}).items()}}

    deductions = 0.0
    for code, z in per_zone.items():
        loss = 0.0
        if z["zeroed"] and d3cfg.get("mode") == "zero_zone_share":
            loss = z["share"]
        else:
            loss = sum(i["cost"] for i in items if i["zone"] == code)
            if cfg.get("cap_zone_loss_at_share") and z["share"]:
                loss = min(loss, z["share"])
        z["loss"] = round(loss, 4)
        z["score"] = round(max(z["share"] - loss, 0.0), 4)
        deductions += loss

    if counts["D3"] and d3cfg.get("mode") == "zero_total":
        pct = 0.0
    else:
        pct = cfg["start_pct"] - deductions
    pct = max(pct, cfg.get("floor_pct", 0.0))
    pct = round(pct + 1e-9, 2)

    rule_index, grade = grade_rule(pct, counts, cfg)

    # Разбивка по процессам (D120/D121). Ключ — код: формулировки переводятся и
    # правятся, коды нет. `loss` — вклад процесса в потерю итога, в той же
    # шкале, что и вычеты по зонам, и сумма вкладов обязана сходиться с
    # `deductions`. Поэтому потеря берётся не суммой `cost` напрямую, а долей
    # от уже посчитанной потери зоны: зона могла быть обнулена по D3 (тогда
    # прочие нарушения в ней ничего не стоят) или упереться в свою долю.
    by_process = {}

    # Оценивается ли процесс — свойство МЕТОДИКИ, а не находок этой проверки.
    # Без этого «нарушений нет» и «нечему быть нарушением» (информационная
    # часть, одни D0) слились бы в одну строку, и чистый процесс читался бы
    # как непроверенный.
    VIOLATION_LEVELS = {"D1", "D2", "D3"}
    scored_processes = set()
    for r in cl_rows:
        levels = r.get("levels") or []
        if isinstance(levels, str):
            levels = re.split(r"[;,]", levels)
        if {str(x).strip().upper() for x in levels} & VIOLATION_LEVELS:
            scored_processes.add((r.get("process_code") or r.get("process_ru") or "").strip())

    def _process(i):
        key = i["process_code"] or i["process_ru"] or "—"
        return by_process.setdefault(key, {"code": i["process_code"],
                                           **lang_fields("name", lambda lang: text_in(i, "process", lang)),
                                           "scored": key in scored_processes,
                                           "D1": 0, "D2": 0, "D3": 0, "loss": 0.0})

    for i in items:
        if i["level"] == ADVICE:
            continue
        p = _process(i)
        p[i["level"]] = p.get(i["level"], 0) + 1

    for code, z in per_zone.items():
        here = [i for i in items if i["zone"] == code]
        if not here or not z["loss"]:
            continue
        if z["zeroed"]:
            # Долю обнулённой зоны делят виновники: D3 стоил зоне всего.
            blamed = [i for i in here if i["level"] == "D3"]
            for i in blamed:
                _process(i)["loss"] += z["loss"] / len(blamed)
        else:
            paid = sum(i["cost"] for i in here)
            for i in here:
                if i["cost"]:
                    _process(i)["loss"] += z["loss"] * i["cost"] / paid

    # Процессы, по которым записей нет, всё равно стоят в таблице нулями:
    # сводка из двух строк вместо семи читается как «остальное не смотрели», а
    # смотрели всё. Порядок строк задаёт тот, кто показывает, не движок.
    for r in cl_rows:
        code = (r.get("process_code") or r.get("process_ru") or "").strip()
        if code and code not in by_process:
            by_process[code] = {"code": r.get("process_code", ""),
                                **lang_fields("name", lambda lang, r=r: r.get(f"process_{lang}", "")),
                                "scored": code in scored_processes,
                                "D1": 0, "D2": 0, "D3": 0, "loss": 0.0}

    for p in by_process.values():
        p["loss"] = round(p["loss"], 4)

    return {"meta": st["meta"], "pct": pct, "grade": grade["grade"],
            "grade_rule": {"index": rule_index, "if": dict(grade.get("if") or {}),
                           "better_if": better_rule_if(grade, cfg)},
            "breakdown": breakdown(items, per_zone, cfg, pct),
            **lang_fields("grade_label", lambda lang: grade.get(f"label_{lang}", "")),
            "counts": counts, "deductions": round(deductions, 2),
            "zones": per_zone, "by_process": by_process, "findings": items,
            # Форма поля приводится к паре «текст + кадры» здесь, один раз: дальше
          # её читают и отчёт, и письмо, и вызывающий через `score --json`.
          "info": {k: info_field(v) for k, v in (st.get("info") or {}).items()}}


def cmd_score(a):
    res = compute(load_state(), load_checklist(), load_zones(), load_cfg())
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    c = res["counts"]
    print(f"Итог: {res['pct']:g}%  оценка {res['grade']} — {res['grade_label_ru']}")
    print(f"Нарушений: D1 = {c['D1']}, D2 = {c['D2']}, D3 = {c['D3']}. Вычтено {res['deductions']:g} п.п.")
    if res.get("scoring_model"):
        for process in res["by_process"].values():
            if process["scored"]:
                print(f"  {process.get('name_ru') or process['code']}: "
                      f"D1 {process['D1']}, D2 {process['D2']}, D3 {process['D3']}, "
                      f"потеряно {process['loss']:g} из {process['weight']:g}%")
        return
    for code, z in res["zones"].items():
        if z["D1"] or z["D2"] or z["D3"]:
            tag = "  ← обнулена (D3)" if z["zeroed"] else ""
            print(f"  {z['name_ru']}: D1 {z['D1']}, D2 {z['D2']}, D3 {z['D3']}, потеряно {z['loss']:g} из {z['share']:g}%{tag}")


# Команды, которые меняют состояние: они и только они берут блокировку.
MUTATING = {"init", "meta", "add", "edit", "photo", "drop", "info"}


def main():
    p = argparse.ArgumentParser(add_help=True)
    s = p.add_subparsers(dest="cmd", required=True)

    i = s.add_parser("index"); i.add_argument("--zone"); i.add_argument("--process"); i.add_argument("--q"); i.set_defaults(fn=cmd_index)
    d = s.add_parser("detail"); d.add_argument("ids"); d.add_argument("--lang", choices=LANGS); d.set_defaults(fn=cmd_detail)
    z = s.add_parser("zones"); z.set_defaults(fn=cmd_zones)
    k = s.add_parser("kinds"); k.set_defaults(fn=cmd_kinds)
    n = s.add_parser("init")
    for f in META_FIELDS:
        n.add_argument(f"--{f}")
    n.set_defaults(fn=cmd_init)
    mt = s.add_parser("meta")
    for f in META_FIELDS:
        mt.add_argument(f"--{f}")
    mt.set_defaults(fn=cmd_meta)
    ad = s.add_parser("add")
    ad.add_argument("--qid", required=True); ad.add_argument("--level", required=True)
    ad.add_argument("--zone", required=True)
    ad.add_argument("--zone-by-person", action="store_true",
                    help="зону назвал человек: вне списка пункта принимается с пометкой (D206)")
    ad.add_argument("--photo", action="append",
                    help="путь к фото; можно указать несколько раз или через запятую")
    ad.add_argument("--comment"); ad.add_argument("--evidence")
    ad.add_argument("--repeat", action="store_true",
                    help="нарушение повторяет запись предыдущей проверки: вычет удваивается (D191)")
    ad.set_defaults(fn=cmd_add)
    ed = s.add_parser("edit")
    ed.add_argument("--n", type=int, required=True)
    ed.add_argument("--qid", "--code", dest="qid")
    ed.add_argument("--level"); ed.add_argument("--zone")
    ed.add_argument("--zone-by-person", action="store_true",
                    help="зону назвал человек: вне списка пункта принимается с пометкой (D206)")
    ed.add_argument("--evidence", "--text", dest="evidence")
    ed.add_argument("--comment")
    ed.add_argument("--repeat", action=argparse.BooleanOptionalAction, default=None,
                    help="отметить (--repeat) или снять (--no-repeat) повтор: вычет удваивается")
    ed.set_defaults(fn=cmd_edit)
    ph = s.add_parser("photo"); ph.add_argument("n", type=int)
    ph.add_argument("--add", action="append"); ph.add_argument("--clear", action="store_true")
    ph.add_argument("--remove", action="append", help="снять этот кадр (последний не снимается)")
    ph.set_defaults(fn=cmd_photo)
    dr = s.add_parser("drop"); dr.add_argument("n", type=int); dr.set_defaults(fn=cmd_drop)
    inf = s.add_parser("info"); inf.add_argument("--qid", required=True); inf.add_argument("--text", required=True)
    inf.add_argument("--photo", action="append",
                     help="путь к кадру поля; можно указать несколько раз или через запятую")
    inf.add_argument("--clear-photos", action="store_true", help="снять приложенные кадры")
    inf.set_defaults(fn=cmd_info)
    ls = s.add_parser("list"); ls.set_defaults(fn=cmd_list)
    sc = s.add_parser("score"); sc.add_argument("--json", action="store_true"); sc.set_defaults(fn=cmd_score)

    a = p.parse_args()
    if a.cmd in MUTATING:
        with state_lock():
            a.fn(a)
    else:
        a.fn(a)


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass
