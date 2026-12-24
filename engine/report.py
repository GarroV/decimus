#!/usr/bin/env python3
"""Собирает итоговый PDF-отчёт и черновик письма партнёру из inspection.json.

  report.py pdf  [--out отчёт.pdf | --out-dir КАТАЛОГ] [--lang ru|en|tr] [--photos all|d2d3|none]
        без --out отчёт уходит в reports/ рядом с состоянием проверки
  report.py letter [--lang ru|en|tr] [--bodies-file ТЕКСТЫ.json]   печатает текст письма в stdout
  report.py letter-builtin             встроенные тексты письма и подстановки (JSON), без проверки
  report.py letter-parts               записанное письма по одной проверке частями (JSON) — для общего письма (D739)
  report.py html [--out отчёт.html] [--lang ru|en|tr] [--photos ...]
        тот же HTML, из которого собирается PDF — для сверки вида и тестов

Рендерер зафиксирован: WeasyPrint (решение D009). Шрифт с кириллицей лежит
в проекте (engine/assets/fonts) и подключается явным путём, чтобы вид отчёта
не зависел от того, что установлено на машине.
"""
import argparse, base64, json, mimetypes, os, re, string, sys, tempfile
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from audit import (  # noqa: E402
    BASE_LANG, LANGS, LETTER_ROLES, compute, info_field, inspection_date, kind_title, load_cfg, load_checklist,
    load_state,
    load_zones, state_dir,
)
from technical_report import render as technical_html  # noqa: E402

# Каталог вывода по умолчанию — рядом с состоянием проверки, но не в соседи
# ему: там же лежат эталонные отчёты (examples/), и сборка их затирала (T104).
REPORT_DIR_NAME = "reports"

T = {
    "ru": {
        'process_method': 'Пункт учитывается один раз за проверку по наибольшему подтверждённому классу во всех местах. D1: {d1} п.п.; D2: {d2} п.п.; подтверждённый повтор: ×{repeat}. D3 обнуляет только процесс. Потеря ограничена весом процесса; буква зависит только от итогового процента. Все наблюдения сохранены ниже.',
        'item_deductions': 'Вычеты по пунктам',
        'places': 'Места наблюдений',
        'same_item': 'учтено вместе с наблюдением №{n}; дополнительного вычета нет',
        'process_zeroed': 'вычета нет: процесс обнулён D3',
        'process_cap': 'вычет ограничен весом процесса',
        'process_zone_note': 'Зоны показывают места наблюдений и не имеют отдельного бюджета. Счётчики ниже относятся к наблюдениям; сводка — к уникальным пунктам.',
        "title": "Отчёт о проверке пиццерии", "unit": "Пиццерия", "city": "Город",
        "partner": "Партнёр", "auditor": "Аудитор", "type": "Вид проверки", "date": "Дата проверки",
        "time": "Время проверки", "started": "начало",
        "result": "Результат проверки", "grade": "Оценка", "score": "Итоговый балл",
        "summary": "Сводка", "crit": "Критичность", "count": "Количество", "cost": "Вычет",
        "processes": "Итог по процессам", "process": "Процесс",
        "zones": "Разбивка по зонам", "zone": "Зона", "share": "Доля", "lost": "Потеряно",
        "left": "Осталось", "findings": "Зафиксированные нарушения", "no_findings":
        "Нарушений не зафиксировано.", "deadline": "Устранить до", "immediately": "немедленно",
        "comment": "Рекомендация", "process": "Процесс", "info": "Дополнительно",
        "appendix": "Приложение. Информационные записи",
        "appendix_note": "Раздел носит справочный характер: перечисленные ниже записи "
                         "не являются нарушениями и не влияют на оценку.",
        "recorded": "Зафиксировано",
        "feedback": "Обратная связь", "strengths": "Сильные стороны",
        "growth": "Зоны роста",
        "method": "Методика расчёта", "zeroed": "обнулена критическим нарушением D3",
        "not_counted": "учтено в обнулении зоны", "page": "стр.",
        "repeat": "повтор — вычет удвоен",
        "advice": "Рекомендация", "notes": "Заметки проверяющего",
        "notes_note": "Общие наблюдения без привязки к пункту чек-листа; на оценку не влияют.",
        "method_text": ("Старт — 100%. Каждое нарушение D1 снижает результат на {d1} п.п., "
                        "каждое D2 — на {d2} п.п. Нарушение D3 полностью сжигает долю той зоны, "
                        "в которой оно зафиксировано. Вопросы, по которым нарушений не зафиксировано, "
                        "считаются выполненными. Нарушение, повторяющее запись предыдущей проверки, "
                        "стоит вдвое дороже. Буква: A — от 95% без D2 и D3; B — от 90% без D3 "
                        "и не более одного D2; C — два и более D2 либо результат ниже 90%; "
                        "D — хотя бы одно нарушение D3."),
        "photo_app": "Фотоприложение",
        "photo_missing": "Фотография не приложена",
        "no_photo": "Без фотофиксации",
    },
    "en": {
        'process_method': 'Each item is scored once per audit using the highest confirmed class across all locations. D1: {d1} pp; D2: {d2} pp; confirmed repeat: ×{repeat}. D3 zeros only its process. Loss is capped at the process weight; the grade depends only on the final percentage. All observations are retained below.',
        'item_deductions': 'Deductions by item',
        'places': 'Observation locations',
        'same_item': 'included with observation #{n}; no additional deduction',
        'process_zeroed': 'no deduction: process zeroed by D3',
        'process_cap': 'deduction capped at process weight',
        'process_zone_note': 'Zones show observation locations and have no separate budget. Counts below refer to observations; the summary counts unique items.',
        "title": "Pizzeria inspection report", "unit": "Store", "city": "City",
        "partner": "Partner", "auditor": "Auditor", "type": "Inspection type", "date": "Inspection date",
        "time": "Inspection time", "started": "started",
        "result": "Result", "grade": "Grade", "score": "Final score",
        "summary": "Summary", "crit": "Severity", "count": "Count", "cost": "Deduction",
        "processes": "Breakdown by process", "process": "Process",
        "zones": "Breakdown by zone", "zone": "Zone", "share": "Share", "lost": "Lost",
        "left": "Remaining", "findings": "Recorded violations", "no_findings":
        "No violations recorded.", "deadline": "Fix by", "immediately": "immediately",
        "comment": "Recommendation", "process": "Process", "info": "Additional information",
        "appendix": "Appendix. Informational records",
        "appendix_note": "This section is for reference only: the records below are not "
                         "violations and do not affect the score.",
        "recorded": "Recorded",
        "feedback": "Feedback", "strengths": "Strengths",
        "growth": "Growth areas",
        "method": "Scoring method", "zeroed": "zeroed by a critical D3 violation",
        "not_counted": "covered by the zone reset", "page": "p.",
        "repeat": "repeat — deduction doubled",
        "advice": "Recommendation", "notes": "Auditor's notes",
        "notes_note": "General observations not tied to a checklist item; they do not affect the score.",
        "method_text": ("Starting score is 100%. Each D1 violation deducts {d1} pp, each D2 "
                        "deducts {d2} pp. A D3 violation burns the entire share of the zone where "
                        "it was recorded. A violation repeating a record of the previous audit costs "
                        "twice as much. Questions with no violation recorded are treated as met. "
                        "Grade: A — 95% or above with no D2 and no D3; B — 90% or above with no D3 "
                        "and at most one D2; C — two or more D2, or a result below 90%; "
                        "D — at least one D3 violation."),
        "photo_app": "Photo appendix",
        "photo_missing": "Photo not attached",
        "no_photo": "No photo taken",
    },
    "tr": {
        'process_method': 'Her madde, tüm konumlardaki en yüksek onaylanmış sınıfıyla denetim başına bir kez puanlanır. D1: {d1} puan; D2: {d2} puan; onaylanmış tekrar: ×{repeat}. D3 yalnızca ilgili süreci sıfırlar. Kayıp süreç ağırlığıyla sınırlıdır; not yalnızca sonuç yüzdesine bağlıdır. Tüm gözlemler aşağıda korunur.',
        'item_deductions': 'Madde bazında kesintiler',
        'places': 'Gözlem konumları',
        'same_item': '#{n} numaralı gözlemle birlikte hesaplandı; ek kesinti yok',
        'process_zeroed': 'kesinti yok: süreç D3 nedeniyle sıfırlandı',
        'process_cap': 'kesinti süreç ağırlığıyla sınırlandı',
        'process_zone_note': 'Bölgeler gözlem konumlarını gösterir ve ayrı puan bütçesi taşımaz. Aşağıdaki sayılar gözlemleri, özet ise benzersiz maddeleri sayar.',
        "title": "Pizzacı denetim raporu", "unit": "Pizzacı", "city": "Şehir",
        "partner": "Ortak", "auditor": "Denetçi", "type": "Denetim türü", "date": "Denetim tarihi",
        "time": "Denetim saati", "started": "başlangıç",
        "result": "Denetim sonucu", "grade": "Not", "score": "Toplam puan",
        "summary": "Özet", "crit": "Önem derecesi", "count": "Adet", "cost": "Puan kesintisi",
        "processes": "Süreçlere göre sonuç", "process": "Süreç",
        "zones": "Bölgelere göre dağılım", "zone": "Bölge", "share": "Pay", "lost": "Kaybedilen",
        "left": "Kalan", "findings": "Tespit edilen uygunsuzluklar", "no_findings":
        "Uygunsuzluk tespit edilmedi.", "deadline": "Son tarih", "immediately": "derhal",
        "comment": "Öneri", "process": "Süreç", "info": "Ek bilgiler",
        "appendix": "Ek. Bilgi amaçlı kayıtlar",
        "appendix_note": "Bu bölüm yalnızca bilgi amaçlıdır: aşağıda listelenen kayıtlar "
                         "uygunsuzluk değildir ve puanı etkilemez.",
        "recorded": "Kaydedilen",
        "feedback": "Geri bildirim", "strengths": "Güçlü yönler",
        "growth": "Gelişim alanları",
        "method": "Puanlama yöntemi", "zeroed": "kritik D3 uygunsuzluğu nedeniyle sıfırlandı",
        "not_counted": "bölgenin sıfırlanmasına dahil edildi", "page": "s.",
        "repeat": "tekrar — kesinti iki katına çıkarıldı",
        "advice": "Öneri", "notes": "Denetçinin notları",
        "notes_note": "Kontrol listesindeki bir maddeye bağlı olmayan genel gözlemler; puanı etkilemez.",
        "method_text": ("Başlangıç puanı %100'dür. Her D1 uygunsuzluğu sonucu {d1} puan, "
                        "her D2 uygunsuzluğu {d2} puan düşürür. D3 uygunsuzluğu, kaydedildiği "
                        "bölgenin payının tamamını sıfırlar. Önceki denetimdeki bir kaydı tekrarlayan "
                        "uygunsuzluk iki kat puan kaybettirir. Uygunsuzluk kaydedilmeyen sorular "
                        "karşılanmış sayılır. Not: A — %95 ve üzeri, D2 ve D3 yok; B — %90 ve üzeri, "
                        "D3 yok ve en fazla bir D2; C — iki veya daha fazla D2 ya da %90'ın altında "
                        "sonuç; D — en az bir D3 uygunsuzluğu."),
        "photo_app": "Fotoğraf eki",
        "photo_missing": "Fotoğraf eklenmedi",
        "no_photo": "Fotoğraf çekilmedi",
    },
}
#: Единицы времени проверки («1 ч 20 мин») и слово в имени файла отчёта — по языкам.
TIME_UNITS = {"ru": ("ч", "мин"), "en": ("h", "min"), "tr": ("sa", "dk")}
FILE_WORDS = {"ru": "Аудит", "en": "Audit", "tr": "Denetim"}
GRADE_COLOR = {"A": "#1E7A45", "B": "#7A6A17", "C": "#B4610F", "D": "#A81E1E"}

# Имя продукта (D106, сужено D107): DECIMUS — имя всей системы, не персона
# бота, и в отчёт ставится как есть на обоих языках — не запись каталога T,
# чтобы никогда не попасть в перевод.
BRAND = "DECIMUS"


def img_tag(path, max_px=1100):
    if not path or not os.path.exists(path):
        return ""
    data = None
    try:
        from PIL import Image
        im = Image.open(path)
        im = im.convert("RGB") if im.mode not in ("RGB", "L") else im
        im.thumbnail((max_px, max_px))
        buf = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
        im.save(buf.name, "JPEG", quality=78, optimize=True)
        data = open(buf.name, "rb").read()
        mime = "image/jpeg"
        os.unlink(buf.name)
    except Exception:
        data = open(path, "rb").read()
        mime = mimetypes.guess_type(path)[0] or "image/jpeg"
    b64 = base64.b64encode(data).decode()
    return f'<img src="data:{mime};base64,{b64}" />'


def load_photo_map(path):
    """Карта «ссылка на кадр → файл». Битую карту не проглатываем.

    В боте кадр хранится идентификатором телеграма, а не путём: скачивает его
    и раскладывает по файлам вызывающий, движок лишь получает готовую карту.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as e:
        sys.exit(f"Карта кадров не читается ({path}): {e}")
    if not isinstance(data, dict):
        sys.exit(f"Карта кадров должна быть объектом «ссылка: путь», а не {type(data).__name__}")
    return {str(k): str(v) for k, v in data.items()}


class Photos:
    """Где взять кадр и что нарисовать, если его нет.

    Пустота на месте фотографии — худший исход: партнёр видит нарушение без
    доказательства и справедливо его оспаривает. Поэтому промах всегда даёт
    видимую отметку в отчёте и строку в stderr, а не тихо пропадает.
    """

    def __init__(self, mapping=None):
        #: None — ссылка считается путём (запуск движка руками). Карта задана —
        #: резолвим только по ней: идентификатор телеграма путём не является.
        self.map = mapping
        self.misses = []

    def path(self, src):
        src = str(src or "")
        if self.map is not None:
            return self.map.get(src) or ""
        return src

    def html(self, src, t):
        tag = img_tag(self.path(src))
        if tag:
            return tag
        self.misses.append(str(src or ""))
        return f'<div class="miss">{esc(t["photo_missing"])}</div>'


def shots_html(f, t, src):
    """Разметка кадров одной записи. Кадров нет — пометка «без фотофиксации» (T163).

    Пустое место под текстом партнёр читал как потерянную фотографию и искал
    кадр, которого никогда не было. Решение владельца D074: сказать прямо, на
    чём запись держится.

    Пометку нельзя путать с отметкой промаха (`Photos.html`): та означает, что
    кадр к записи привязан, а файл по ссылке не нашёлся, — это дефект сборки, и
    он остаётся красным. Здесь кадра и не было.

    Пометка появляется ровно там, где показываются кадры: вызов из раздела
    нарушений подчинён режиму `--photos`, вызов из приложения — нет.
    """
    shots = f.get("photos") or ([f["photo"]] if f.get("photo") else [])
    if not shots:
        return [f'<div class="nophoto">{esc(t["no_photo"])}</div>']
    return ['<div class="shots">'] + [src.html(x, t) for x in shots] + ["</div>"]


def clean_q(text):
    """Убирает служебный префикс вида «(D1, D2) » и хвост «(D1)» из формулировки пункта."""
    t = re.sub(r"^\s*\(\s*D[0-9](\s*,\s*D[0-9])*\s*\)\s*", "", str(text or ""))
    t = re.sub(r"\s*\(\s*D[0-9](\s*,\s*D[0-9])*\s*\)\s*$", "", t)
    return t.strip()


def advice_html(f, t, qk, src):
    """Рекомендация к пункту: метка, пункт, что сделать, кадры — без процесса и срока."""
    out = ['<div class="f">',
           f'<div class="h"><span class="badge R">{esc(t["advice"])}</span> {esc(item_title(f, qk))}</div>',
           f'<div class="c">{esc((f.get("evidence") or "").strip())}</div>']
    if f.get("photos"):
        out.extend(shots_html(f, t, src))
    out.append("</div>")
    return out


def item_label(code, row, lang):
    """Метка пункта для человека — «Порядок 13», а не `CLN13` (решение владельца 20.10.2026).

    Единственная копия правила `src/domain/item_label.py` в движке: движок — отдельный
    подпроцесс и `src` не импортирует. Расхождение двух копий стережёт
    `tests/test_item_label_parity.py`. Нет названия процесса или номера — сам код:
    пункт, которого нет в методике, честно остаётся кодом.
    """
    found = re.search(r"(\d+)$", code.strip())
    if found is None or not row:
        return code
    process = next((str(row[key]).strip() for key in (f"process_{code}" for code in (lang, *LANGS))
                    if row.get(key)), "")
    return f"{process} {int(found.group(1))}" if process else code


def item_title(f, qk):
    """Название пункта стандарта на языке ПЕЧАТИ, без служебной пометки класса.

    Формулировка пункта — данные методики, и они двуязычные: перевод здесь
    законный, в отличие от слов аудитора, которые не переводятся никогда.
    Заголовок нарушения в отчёте, строка приложения и ссылка на пункт в письме
    обязаны называть пункт одинаково — иначе три копии одного правила
    разъедутся на первой же правке (T234).
    """
    return clean_q(f.get(qk) or f.get(f"question_{BASE_LANG}"))


def recorded_text(f, qk):
    """Формулировка записи для печати партнёру — без служебной пометки класса (D115).

    Ручной выбор пункта по кадру БЕЗ комментария кладёт в запись вопрос пункта
    целиком (`src/bot/routers/record.py`: `text=proposal.note.strip() or
    item.title`), а управляющая компания ставит классы в начало самой
    формулировки: `(D1, D2) Заготовка размечена ярлыком образца А`. Пометка
    внутренняя — она говорит, какими классами пункт вообще можно нарушить, — и
    партнёру не адресована. С кнопки её сняли раньше (T217), и до этой правки
    отчёт на тех же данных расходился с кнопкой.

    **Снимается она только с вопроса методики, не со слов аудитора.** Условие —
    формулировка записи совпадает со строкой методики (на любом из двух языков:
    записывают на языке проверки, а печатать могут на другом). Не совпала —
    значит её писал человек, и скобка в ней его: продукт не правит слова
    аудитора регулярным выражением. Списка классов для различения не нужно,
    сравнивается строка методики со строкой методики — как в T217.

    **Слов нет — и текста нет** (T248). Пустая формулировка подменялась здесь
    формулировкой ПУНКТА, да ещё на языке печати: вопросы методики написаны как
    утверждение нормы, и у отклонения оказывался текст, читающийся как «всё в
    порядке». В отчёте это не всплывало (строка `Зафиксировано:` печатается
    только при непустой формулировке), а письмо на тех же данных выдавало пункт
    за находку. Кто печатает пустую запись, решает теперь место печати: отчёт
    строки не печатает вовсе, письмо называет пункт пунктом (`letter_text`).
    """
    text = str(f.get("evidence") or "").strip()
    if not text:
        return ""
    if any(text == str(f.get(f"question_{code}") or "").strip() for code in LANGS):
        return clean_q(text)
    return text


def esc(s):
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


FONT_DIR = os.path.join(HERE, "assets", "fonts")
FONT_FAMILY = "Audit Sans"


def font_css():
    """Кириллический шрифт из проекта, а не из системы.

    Без этого на чистом контейнере вместо букв получаются квадратики, а вид
    отчёта зависит от того, что стоит на машине сборки.
    """
    faces = []
    for name, weight in (("DejaVuSans.ttf", "normal"), ("DejaVuSans-Bold.ttf", "bold")):
        path = os.path.join(FONT_DIR, name)
        if os.path.exists(path):
            faces.append(f'@font-face {{ font-family: "{FONT_FAMILY}"; font-weight: {weight}; '
                         f'font-style: normal; src: url("file://{quote(path)}"); }}')
    if not faces:
        sys.stderr.write(f"ВНИМАНИЕ: шрифта отчёта нет в {FONT_DIR}, "
                         "вид зависит от шрифтов машины\n")
    return "\n".join(faces)


def page_css(t):
    """Страница и её номер — CSS Paged Media, нижний колонтитул `@bottom-center`.

    Подпись берётся из словаря языка: отчёт печатают и подшивают, и английский
    экземпляр не должен получить русское «стр.».
    """
    label = str(t["page"]).replace('"', "")
    return (
        "@page { size: A4; margin: 16mm 14mm 18mm 14mm;\n"
        '  @bottom-center { content: "' + label + ' " counter(page) " / " counter(pages);\n'
        '    font-family: "Audit Sans", "DejaVu Sans", Arial, sans-serif;\n'
        "    font-size: 6.5pt; color: #6F6880; } }\n"
    )


CSS = """
body { font-family: "Audit Sans", "DejaVu Sans", "Helvetica Neue", Arial, sans-serif; color:#23202B; font-size:10.5pt; line-height:1.3; }
.brand { font-size:9.5pt; font-weight:700; letter-spacing:2pt; text-transform:uppercase; color:#7A56B8; margin:0 0 1mm 0; }
h1 { font-size:19pt; margin:0 0 2mm 0; color:#3F2A63; letter-spacing:-.2pt; }
h2 { font-size:12.5pt; margin:6mm 0 2.5mm 0; color:#3F2A63; border-bottom:1.4pt solid #E6E1EF; padding-bottom:1.2mm; page-break-after:avoid; page-break-inside:avoid; }
h2.sec-findings { page-break-before:always; margin-top:0; }
.meta { width:100%; border-collapse:collapse; margin-top:3mm; }
.meta td { padding:0.8mm 0; vertical-align:top; font-size:10pt; line-height:1.15; }
.meta td.k { color:#6F6880; width:38mm; }
.hero { margin:4mm 0 0 0; padding:3.5mm 6mm; border-radius:3mm; background:#F6F4FA; border:1pt solid #E6E1EF; }
.hero td { vertical-align:middle; }
.hero .g { font-size:40pt; font-weight:bold; line-height:1; padding-right:8mm; white-space:nowrap; }
.hero .p { font-size:22pt; font-weight:bold; color:#3F2A63; line-height:1.2; }
.hero .l { color:#6F6880; font-size:9.5pt; text-transform:uppercase; letter-spacing:.5pt; line-height:1.2; }
table.d { width:100%; border-collapse:collapse; margin-top:2.5mm; font-size:9.5pt; line-height:1.2; }
table.d th { background:#F6F4FA; color:#3F2A63; text-align:left; padding:1.3mm 2.5mm; border:.6pt solid #E0DAEA; font-weight:600; }
table.d td { padding:1.3mm 2.5mm; border:.6pt solid #E6E1EF; vertical-align:top; }
table.d td.n { text-align:right; white-space:nowrap; }
tr.z0 td { background:#FCEFEF; }
.badge { display:inline-block; padding:.4mm 2mm; border-radius:1.4mm; color:#fff; font-size:8.5pt; font-weight:bold; }
.D1 { background:#8A8496; } .D2 { background:#C2700F; } .D3 { background:#A81E1E; }
.R { background:#2F6B4F; }
.f { margin:0 0 3mm 0; padding:2.2mm 0 0 0; border-top:.6pt solid #EDE9F3; page-break-inside:avoid; }
.f .h { font-weight:600; }
.f .m { color:#6F6880; font-size:9pt; margin-top:.8mm; }
.f .c { margin-top:1mm; font-size:9.5pt; }
.f .shots, .info .shots { margin-top:1.5mm; }
.f .miss, .info .miss { display:inline-block; box-sizing:border-box; width:78mm; padding:9mm 4mm; margin:0 2mm 2mm 0; text-align:center; color:#A81E1E; background:#FCEFEF; border:1pt dashed #D08A8A; border-radius:1.5mm; font-size:9pt; }
.f .nophoto { display:inline-block; margin-top:1.5mm; padding:.9mm 2.5mm; color:#6F6880; background:#F6F4FA; border:.6pt solid #E0DAEA; border-radius:1.2mm; font-size:8.8pt; }
.f img, .info img { max-width:78mm; max-height:70mm; margin:0 2mm 2mm 0; border:1pt solid #E0DAEA; border-radius:1.5mm; }
.zh { margin:4.5mm 0 1mm 0; font-weight:bold; color:#3F2A63; font-size:11pt; page-break-after:avoid; page-break-inside:avoid; }
.note { color:#6F6880; font-size:8.8pt; margin-top:3mm; line-height:1.35; }
.info p { margin:1.2mm 0; }
.info p.info-photo-heading { break-after:avoid; page-break-after:avoid; }
.info .k { color:#6F6880; }
"""


def deadline_text(f, t):
    """Срок устранения по нарушению. Письмо на него ссылается — печатаем в отчёте."""
    if f["level"] == "D3" or not f.get("days"):
        return t["immediately"]
    return fmt_date(f.get("due")) or t["immediately"]


def _stamp(value):
    """ISO со смещением -> aware datetime в UTC; пусто или без смещения — None (не гадаем)."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if dt.tzinfo is None or dt.utcoffset() is None:
        return None
    return dt.astimezone(timezone.utc).replace(second=0, microsecond=0)


def inspection_time(meta, lang):
    """Строка шапки «Время проверки» (D730): `10:15–12:40 (2 ч 25 мин)` по часам страны.

    Ключи meta: `started_at`, `finished_at` (ISO со смещением), `tz` (IANA). Нет начала —
    пустая строка и строки в шапке нет: ничего не досчитывается и не оценивается. Нет
    конца (или он раньше начала) — только «начало 10:15». Нет зоны — UTC с видимой
    пометкой, а не молчаливо «местное». Минуты — по показанным ЧЧ:ММ, чтобы строка сходилась.
    """
    begin = _stamp(meta.get("started_at"))
    if begin is None:
        return ""
    tz_name = meta.get("tz")
    try:
        tz = ZoneInfo(tz_name) if tz_name else timezone.utc
    except Exception:
        tz, tz_name = timezone.utc, None
    suffix = "" if tz_name else " UTC"
    end = _stamp(meta.get("finished_at"))
    clock = lambda d: d.astimezone(tz).strftime("%H:%M")
    if end is None or end < begin:
        return f"{T[lang]['started']} {clock(begin)}{suffix}"
    mins = int((end - begin).total_seconds() // 60)
    h, mm = divmod(mins, 60)
    unit_h, unit_m = TIME_UNITS[lang]
    span = " ".join(x for x in (f"{h} {unit_h}" if h else "", f"{mm} {unit_m}" if mm or not h else "") if x)
    return f"{clock(begin)}–{clock(end)}{suffix} ({span})"


def build_html(res, lang, photos, src=None, speech_lang=None):
    t = T[lang]
    src = Photos() if src is None else src
    m = res["meta"]
    cl = {r["id"]: r for r in load_checklist()}
    qk = f"question_{lang}"
    pk = f"process_{lang}"
    zk = f"zone_name_{lang}"
    nk = f"name_{lang}"
    g = res["grade"]
    h = [f"<style>{font_css()}\n{page_css(t)}\n{CSS}</style>",
         f'<div class="brand">{esc(BRAND)}</div>', f"<h1>{esc(t['title'])}</h1>",
         '<table class="meta">']
    # Вид проверки стоит в шапке самого отчёта, а не только в письме (T180,
    # решение D084): партнёру важно видеть в документе, плановая это проверка
    # или повторная, а письмо к документу не подшивают. Подпись `t["type"]`
    # лежала в словаре с самого начала и пустовала — печатать её было нечем
    # после снятия таблицы `TYPE_EN` (T177).
    #
    # Слово берётся тем же `inspection_kind`, что и письмо, а не собственным
    # обращением к таблице видов: два места, превращающих код в слово, — это два
    # места, которые разойдутся, и разойдутся молча. Оттуда же и правило языка:
    # `lang` здесь — язык СОБИРАЕМОГО документа, поэтому английский отчёт по
    # русской проверке называет вид по-английски, а не так, как его записали.
    for k, v in ((t["unit"], m.get("unit")), (t["city"], m.get("city")),
                 (t["partner"], m.get("partner")),
                 (t["auditor"], m.get("auditor")),
                 (t["type"], inspection_kind(m, lang)),
                 (t["date"], fmt_date(m.get("date"))),
                 (t["time"], inspection_time(m, lang))):
        if v:
            h.append(f'<tr><td class="k">{esc(k)}</td><td>{esc(v)}</td></tr>')
    h.append("</table>")

    label = res[f"grade_label_{lang}"]
    h.append(f'''<div class="hero"><table class="hero" style="border:0;padding:0;margin:0"><tr>
      <td class="g" style="color:{GRADE_COLOR.get(g,'#3F2A63')}">{esc(g)}</td>
      <td><div class="l">{esc(t['score'])}</div><div class="p">{res['pct']:g}%</div>
      <div class="l" style="margin-top:1mm">{esc(label)}</div></td></tr></table></div>''')

    # Обратная связь аудитора (D663) — сразу под оценкой, на первой странице:
    # партнёр читает её раньше таблиц. Текст как записан; поля с этой ролью в
    # приложении ниже не повторяются. Язык записи не совпал — блока нет (см.
    # `feedback_parts`), а в приложении поле тоже не печатается: роль у него
    # прежняя, и дубль на чужом языке вернул бы то, что блок убрал.
    fb, _skipped, _recorded = feedback_parts(res, lang, speech_lang)
    if fb:
        h.append(f'<h2 class="fb">{esc(t["feedback"])}</h2><div class="info fb">')
        for role in FEEDBACK_ROLES:
            if role in fb:
                h.append(f'<p><span class="k">{esc(t[role])}:</span> '
                         f'{esc(fb[role]).replace(chr(10), "<br/>")}</p>')
        h.append("</div>")

    c = res["counts"]
    process_model = bool(res.get("scoring_model"))
    cfg = load_cfg()
    h.append(f"<h2>{esc(t['summary'])}</h2>")
    h.append(f'<table class="d"><tr><th>{esc(t["crit"])}</th><th>{esc(t["count"])}</th><th>{esc(t["cost"])}</th></tr>')
    for lv in ("D1", "D2", "D3"):
        if lv == "D3":
            cost = "-" if not c["D3"] else ", ".join(
                f"{z[nk]} → 0" for z in (res["by_process"] if process_model else res["zones"]).values() if z["zeroed"])
        else:
            actual = sum(x["cost"] for x in res["findings"] if x["level"] == lv)
            cost = f"−{actual:g}%" if c[lv] else "—"
        h.append(f'<tr><td><span class="badge {lv}">{lv}</span></td><td class="n">{c[lv]}</td><td>{esc(cost)}</td></tr>')
    h.append("</table>")

    # Итог по процессам (D120/D121) идёт перед зонами: зона говорит, куда идти
    # чинить, процесс — что именно разъехалось в работе. Потеря здесь в той же
    # шкале, что и у зон, и сумма по столбцу равна общему вычету.
    h.append(f"<h2>{esc(t['processes'])}</h2>")
    h.append(f'<table class="d"><tr><th>{esc(t["process"])}</th>'
             f'<th>D1</th><th>D2</th><th>D3</th><th>{esc(t["lost"])}</th>'
             + (f'<th>{esc(t["share"])}</th><th>{esc(t["left"])}</th>' if process_model else "")
             + "</tr>")
    procs = sorted(res["by_process"].items(), key=lambda kv: (-kv[1]["loss"], kv[1][nk]))
    for _code, pr in procs:
        # Прочерк — только у процесса, которому нечему быть нарушением
        # (информационная часть, одни D0). Процесс, который оценивается и чист,
        # обязан показать 0%: прочерк на его месте читался бы как «не смотрели».
        lost = f'{pr["loss"]:g}%' if pr.get("scored", True) else "—"
        h.append(f'<tr><td>{esc(pr[nk])}</td>'
                 f'<td class="n">{pr["D1"] or ""}</td><td class="n">{pr["D2"] or ""}</td>'
                 f'<td class="n">{pr["D3"] or ""}</td><td class="n">{lost}</td>'
                 + (f'<td class="n">{pr["weight"]:g}%</td><td class="n">{pr["score"]:g}%</td>'
                    if process_model and pr["scored"] else "<td>—</td><td>—</td>"
                    if process_model else "") + "</tr>")
    h.append("</table>")

    if process_model:
        h.append(f"<h2>{esc(t['item_deductions'])}</h2>")
        h.append(f'<table class="d"><tr><th>{esc(t["process"])}</th>'
                 f'<th>{esc(t["crit"])}</th><th>{esc(t["places"])}</th>'
                 f'<th>{esc(t["cost"])}</th></tr>')
        scored_items = {f["qid"]: f for f in res["findings"]}
        for line in res["breakdown"]["lines"]:
            places = ", ".join(res["zones"][z][nk] for z in line["zones"])
            note = t.get(line["loss_reason"], "")
            if line["repeat"] and line["level"] != "D3":
                note = f"{t['repeat']} · {note}" if note else t["repeat"]
            h.append(f'<tr><td>{esc(item_title(scored_items[line["qid"]], qk))}</td>'
                     f'<td>{esc(line["level"])}</td><td>{esc(places)}</td>'
                     f'<td>−{line["loss"]:g}% {esc(note)}</td></tr>')
        h.append('</table>')
        h.append(f'<p class="note">{esc(t["process_zone_note"])}</p>')

    h.append(f"<h2>{esc(t['zones'])}</h2>")
    h.append(f'<table class="d"><tr><th>{esc(t["zone"])}</th>'
             f'<th>D1</th><th>D2</th><th>D3</th>'
             + ("" if process_model else f'<th>{esc(t["lost"])}</th><th>{esc(t["left"])}</th>') + "</tr>")
    for code, z in res["zones"].items():
        cls = ' class="z0"' if z["zeroed"] else ""
        h.append(f'<tr{cls}><td>{esc(z[nk])}</td>'
                 f'<td class="n">{z["D1"] or ""}</td><td class="n">{z["D2"] or ""}</td>'
                 f'<td class="n">{z["D3"] or ""}</td>'
                 + ("" if process_model else f'<td class="n">{z["loss"]:g}%</td>'
                    f'<td class="n">{z.get("score", 0):g}%</td>') + "</tr>")
    h.append("</table>")

    h.append(f"<h2 class=\"sec-findings\">{esc(t['findings'])}</h2>")
    VIOL = ("D1", "D2", "D3")
    ADVICE, NOTE_QID = "R", "NOTE"
    fs = [f for f in res["findings"] if f["level"] in VIOL]
    # Рекомендация к пункту (D201) — в разделе своей зоны после нарушений;
    # общая заметка (D314) — своим разделом в конце отчёта.
    advice = [f for f in res["findings"] if f["level"] == ADVICE and f["qid"] != NOTE_QID]
    general = [f for f in res["findings"] if f["level"] == ADVICE and f["qid"] == NOTE_QID]
    notes = [f for f in res["findings"] if f["level"] not in VIOL and f["level"] != ADVICE]
    if not fs:
        h.append(f"<p>{esc(t['no_findings'])}</p>")
    order = {"D3": 0, "D2": 1, "D1": 2}
    by_zone = {}
    for f in fs + advice:
        by_zone.setdefault(f[zk], []).append(f)
    for zname, lst in by_zone.items():
        zeroed = not process_model and any(x["level"] == "D3" for x in lst)
        suffix = f" — {t['zeroed']}" if zeroed else ""
        h.append(f'<div class="zh">{esc(zname)}{esc(suffix)}</div>')
        for f in sorted(lst, key=lambda x: (order.get(x["level"], 9), x["n"])):
            if f["level"] == ADVICE:
                h.extend(advice_html(f, t, qk, src))
                continue
            nc = "" if f["counted"] or f["level"] == "D3" else f' · {t["not_counted"]}'
            if process_model:
                reason = f.get("loss_reason", "")
                nc = f' · {t[reason].format(n=f.get("collapsed_into"))}' if reason in t else ""
            # Повтор назван у самой записи, а не только в разделе методики:
            # партнёр сверяет цену по строке, и вычет, выросший вдвое без
            # объяснения рядом, читается как ошибка расчёта (#359). У записи,
            # не попавшей в цену, пометка молчит — удваивать там нечего.
            if f.get("score_repeat", f.get("repeat")) and f["counted"] and f["level"] != "D3":
                nc += f' · {t["repeat"]}'
            h.append(f'<div class="f" id="finding-{f["n"]}">')
            h.append(f'<div class="h"><span class="badge {f["level"]}">{f["level"]}</span> '
                     f'{esc(item_title(f, qk))}</div>')
            # Условие стоит на самом печатаемом тексте, а не на наличии поля:
            # формулировка из одних пробелов проходила проверку «запись есть» и
            # печаталась подставленным вопросом пункта (T248).
            записано = recorded_text(f, qk)
            if записано:
                h.append(f'<div class="c"><b>{esc(t["recorded"])}:</b> {esc(записано)}</div>')
            if f.get("comment"):
                h.append(f'<div class="c">{esc(t["comment"])}: {esc(f["comment"])}</div>')
            h.append(f'<div class="m">{esc(t["process"])}: {esc(f.get(pk) or "")}{esc(nc)}'
                     f' · {esc(t["deadline"])}: {esc(deadline_text(f, t))}</div>')
            if photos == "all" or (photos == "d2d3" and f["level"] in ("D2", "D3")):
                h.extend(shots_html(f, t, src))
            h.append("</div>")

    # Все заполненные поля идут партнёру. Прежде трое из них (INF01, INF05,
    # INF06) вычёркивались списком HIDDEN_INFO: аудитор их заполнял, а в
    # отчёте они не появлялись — молча. Решение владельца D069: «Собирать и
    # печатать в отчёте» (T159).
    # Поля с ролью обратной связи ушли на первую страницу блоком выше (D663) и
    # здесь не дублируются — ни при вставленном блоке, ни при несовпавшем языке.
    fed = {r["id"] for r in load_checklist() if r.get("letter_role")}
    info = {k: v for k, v in (res.get("info") or {}).items() if k not in fed}
    # Feedback text is already above. Its photos still belong in the appendix,
    # including photo-only answers and reports in another language.
    feedback_photos = {k: info_field(v)["photos"] for k, v in (res.get("info") or {}).items()
                       if k in fed and info_field(v)["photos"]}
    if notes or info or feedback_photos:
        h.append(f'<h2 class="sec-findings">{esc(t["appendix"])}</h2>')
        h.append(f'<div class="note">{esc(t["appendix_note"])}</div>')
        if info:
            h.append('<div class="info">')
            for k, v in info.items():
                q = (cl.get(k, {}).get(qk) or cl.get(k, {}).get(f"question_{BASE_LANG}")
                     or item_label(k, cl.get(k), lang))
                # Маркер класса срезаем так же, как у формулировки нарушения
                # ниже: партнёру он не адресован, а до T159 поля не печатались
                # вовсе, и увидеть это было негде.
                поле = info_field(v)
                h.append(f'<p><span class="k">{esc(clean_q(q))}:</span> {esc(поле["text"])}</p>')
                # Кадр поля печатается всегда, как и кадры записей приложения:
                # режим `--photos` управляет разделом нарушений, а приложение
                # показывает доказательства независимо от него (T163).
                #
                # Пометки «Без фотофиксации» (D074) у поля НЕТ намеренно: она
                # отвечает на вопрос «где фотография» у записи, которая обычно
                # с кадром, а информационное поле — это текстовый ответ, и у
                # большинства полей (даты, «да/нет», зоны роста) кадра не
                # бывает по сути. Пометка на каждом из них стала бы шумом и
                # обесценила бы себя там, где значит дело.
                if поле["photos"]:
                    h.append('<div class="shots">'
                             + "".join(src.html(x, t) for x in поле["photos"]) + "</div>")
            h.append("</div>")
        for k, shots in feedback_photos.items():
            q = (cl.get(k, {}).get(qk) or cl.get(k, {}).get(f"question_{BASE_LANG}")
                 or item_label(k, cl.get(k), lang))
            h.append('<div class="info"><p class="info-photo-heading"><span class="k">'
                     + esc(clean_q(q)) + ':</span></p><div class="shots">'
                     + "".join(src.html(ref, t) for ref in shots) + '</div></div>')
        for f in sorted(notes, key=lambda x: x["n"]):
            if True:
                h.append(f'<div class="f" id="finding-{f["n"]}">')
                h.append(f'<div class="h">{esc(item_title(f, qk))}</div>')
                записано = recorded_text(f, qk)
                if записано:
                    h.append(f'<div class="c">{esc(записано)}</div>')
                if f.get("comment"):
                    h.append(f'<div class="c">{esc(t["comment"])}: {esc(f["comment"])}</div>')
                h.extend(shots_html(f, t, src))
                h.append("</div>")

    if general:
        h.append(f'<h2 class="sec-findings">{esc(t["notes"])}</h2>')
        h.append(f'<div class="note">{esc(t["notes_note"])}</div>')
        for f in sorted(general, key=lambda x: x["n"]):
            h.append(f'<div class="f" id="finding-{f["n"]}">')
            h.append(f'<div class="m">{esc(f[zk])}</div>')
            h.append(f'<div class="c">{esc((f.get("evidence") or "").strip())}</div>')
            if f.get("photos"):
                h.extend(shots_html(f, t, src))
            h.append("</div>")

    h.append(technical_html(res.get("technical_snapshot"), lang,
                           {code: z.get(nk) or z.get("name_ru") or code
                            for code, z in res["zones"].items()},
                           lambda ref: src.html(ref, t)))
    h.append(f'<div class="note"><b>{esc(t["method"])}.</b> '
             + esc(t["process_method" if process_model else "method_text"].format(
                 d1=cfg["penalty"]["D1"], d2=cfg["penalty"]["D2"], repeat=cfg.get("repeat_multiplier", 1))) + "</div>")
    return "<html><head><meta charset='utf-8'/></head><body>" + "".join(h) + "</body></html>"


PDF_MIN_BYTES = 1000


def pdf_problem(path):
    """Почему собранное не является отчётом. None — отчёт на месте."""
    if not os.path.exists(path):
        return "файл не создан"
    size = os.path.getsize(path)
    if size < PDF_MIN_BYTES:
        return f"файл слишком мал ({size} байт)"
    with open(path, "rb") as f:
        if f.read(5) != b"%PDF-":
            return "собран файл, но это не PDF"
    return None


def html_to_pdf(html, out):
    """Собрать PDF рядом во временный файл и подменить им out только после проверки.

    Провал сборки обязан быть провалом вызова. Раньше успехом считалось само
    наличие файла по пути --out: прошлый отчёт из этой же папки засчитывался
    за собранный, и вызов возвращал 0, ничего не собрав.
    """
    d = os.path.dirname(os.path.abspath(out)) or "."
    if not os.path.isdir(d):
        sys.exit(f"Папки {d} нет — некуда класть отчёт")
    hf = tempfile.NamedTemporaryFile(suffix=".html", delete=False, mode="w", encoding="utf-8")
    hf.write(html)
    hf.close()
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".report-", suffix=".pdf")
    os.close(fd)
    try:
        try:
            from weasyprint import HTML
        except Exception as e:
            sys.exit(f"Рендерер PDF недоступен: {e}. Нужен WeasyPrint 70.x и системные "
                     f"библиотеки Pango. HTML сохранён: {hf.name}")
        try:
            HTML(filename=hf.name).write_pdf(tmp)
        except Exception as e:
            sys.exit(f"Не удалось собрать PDF: {e}. HTML сохранён: {hf.name}")
        bad = pdf_problem(tmp)
        if bad:
            sys.exit(f"Сборка PDF не дала отчёта: {bad}. HTML сохранён: {hf.name}")
        # mkstemp даёт 0600 — отчёт должен получить обычные права, как любой файл.
        mask = os.umask(0)
        os.umask(mask)
        os.chmod(tmp, 0o666 & ~mask)
        os.replace(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    os.unlink(hf.name)
    return out


# Два шаблона, а не один с условными вставками: при чистой проверке письмо
# не должно требовать план действий по нарушениям, которых нет. Обе боевые
# проверки были именно такими, и оба письма переписывались руками.
LETTER_PLAN = {
    "ru": """Тема: Результаты проверки — {unit}, {date}: оценка {grade} ({pct}%)

Здравствуйте!

{date} мы провели проверку пиццерии {unit}{city}. Вид проверки — {type}.

Итоговая оценка — {grade} ({pct}%).{grade_note}

{good_block}Что зафиксировали:
{summary_lines}
{critical_block}Во вложении — подробный отчёт с фотографиями. По результатам проверки просим подготовить план устранения выявленных отклонений.

{end_block}Спасибо за работу. Готовы обсудить любой пункт отчёта и помочь с приоритизацией.""",
    "en": """Subject: Inspection results — {unit}, {date}: grade {grade} ({pct}%)

Hello,

On {date} we inspected the {unit} store{city}. Inspection type: {type}.

The final grade is {grade} ({pct}%).{grade_note}

{good_block}What we recorded:
{summary_lines}
{critical_block}Attached is the detailed report with photographs. Following the inspection, please prepare an action plan to address the identified deviations.

{end_block}Thank you for your work. We are happy to walk through any item in the report and help with prioritisation.""",
    "tr": """Konu: Denetim sonuçları — {unit}, {date}: not {grade} (%{pct})

Merhaba,

{date} tarihinde {unit} pizzacısını denetledik{city}. Denetim türü: {type}.

Nihai not: {grade} (%{pct}).{grade_note}

{good_block}Tespit ettiklerimiz:
{summary_lines}
{critical_block}Fotoğraflı ayrıntılı rapor ekte yer almaktadır. Denetim sonucunda, tespit edilen uygunsuzlukların giderilmesine yönelik bir eylem planı hazırlamanızı rica ederiz.

{end_block}Çalışmanız için teşekkür ederiz. Rapordaki her maddeyi sizinle değerlendirmeye ve önceliklendirme konusunda destek olmaya hazırız.""",
}
LETTER_CLEAN = {
    "ru": """Тема: Результаты проверки — {unit}, {date}: оценка {grade} ({pct}%)

Здравствуйте!

{date} мы провели проверку пиццерии {unit}{city}. Вид проверки — {type}.

Итоговая оценка — {grade} ({pct}%).{grade_note}

{good_block}{critical_block}Нарушений не зафиксировано. Во вложении — подробный отчёт с фотографиями. План устранения нарушений не требуется.

{end_block}Спасибо за работу. Готовы обсудить любой пункт отчёта.""",
    "en": """Subject: Inspection results — {unit}, {date}: grade {grade} ({pct}%)

Hello,

On {date} we inspected the {unit} store{city}. Inspection type: {type}.

The final grade is {grade} ({pct}%).{grade_note}

{good_block}{critical_block}No violations were recorded. Attached is the detailed report with photographs. No action plan to address violations is required.

{end_block}Thank you for your work. We are happy to walk through any item in the report.""",
    "tr": """Konu: Denetim sonuçları — {unit}, {date}: not {grade} (%{pct})

Merhaba,

{date} tarihinde {unit} pizzacısını denetledik{city}. Denetim türü: {type}.

Nihai not: {grade} (%{pct}).{grade_note}

{good_block}{critical_block}Uygunsuzluk tespit edilmedi. Fotoğraflı ayrıntılı rapor ekte yer almaktadır. Uygunsuzlukların giderilmesi için eylem planı gerekmemektedir.

{end_block}Çalışmanız için teşekkür ederiz. Rapordaki her maddeyi sizinle değerlendirmeye hazırız.""",
}
# Проверка без единой записи. Отдельный шаблон, а не «чистое письмо с нулём»:
# блок «Что отметили» при отсутствии записей заставляет партнёра искать
# в отчёте находки, которых нет (T128).
LETTER_EMPTY = {
    "ru": """Тема: Результаты проверки — {unit}, {date}: оценка {grade} ({pct}%)

Здравствуйте!

{date} мы провели проверку пиццерии {unit}{city}. Вид проверки — {type}.

Итоговая оценка — {grade} ({pct}%).{grade_note} Нарушений не зафиксировано.

{good_block}{critical_block}Отчёт с разбивкой по зонам — во вложении. Плана действий не ждём.

{end_block}Спасибо за работу. Готовы обсудить любой пункт отчёта.""",
    "en": """Subject: Inspection results — {unit}, {date}: grade {grade} ({pct}%)

Hello,

On {date} we inspected the {unit} store{city}. Inspection type: {type}.

The final grade is {grade} ({pct}%).{grade_note} No violations were recorded.

{good_block}{critical_block}The report, with the breakdown by zone, is attached. No action plan is expected.

{end_block}Thank you for your work. We are happy to walk through any item in the report.""",
    "tr": """Konu: Denetim sonuçları — {unit}, {date}: not {grade} (%{pct})

Merhaba,

{date} tarihinde {unit} pizzacısını denetledik{city}. Denetim türü: {type}.

Nihai not: {grade} (%{pct}).{grade_note} Uygunsuzluk tespit edilmedi.

{good_block}{critical_block}Bölgelere göre dağılımı içeren rapor ekte yer almaktadır. Eylem planı beklenmemektedir.

{end_block}Çalışmanız için teşekkür ederiz. Rapordaki her maddeyi sizinle değerlendirmeye hazırız.""",
}
#: Виды письма и их встроенные тексты. Название вида — «слот» шаблона: админка УК хранит
#: свой текст на слот и язык (D608, #1130), и движок берёт его вместо встроенного.
LETTER_BODIES = {"plan": LETTER_PLAN, "clean": LETTER_CLEAN, "empty": LETTER_EMPTY}
#: Подстановки, которые движок умеет в тексте письма (блоки). Тот же перечень
#: в `src/domain/letter_template.py`: проверка при сохранении там, а здесь — страховка
#: на случай текста, лёгшего в обход экрана; расхождение ловит `tests/test_letter_template.py`.
LETTER_FIELDS = ("unit", "date", "city", "type", "grade", "pct", "grade_note", "summary_lines",
                 "critical_block", "good_block", "end_block", "plan_due")


def letter_body_problem(body):
    """Почему текст письма не годится как шаблон, или пусто. Неизвестная подстановка — отказ."""
    if not body.strip():
        return "текст шаблона пуст"
    try:
        parsed = list(string.Formatter().parse(body))
    except ValueError as exc:
        return f"разметка подстановок нарушена ({exc}); одиночную скобку пишут двойной"
    for _, name, spec, conv in parsed:
        if name is None:
            continue
        if name not in LETTER_FIELDS:
            return f"неизвестная подстановка {{{name}}}; доступны: {', '.join(LETTER_FIELDS)}"
        if spec or conv:
            return f"у подстановки {{{name}}} не бывает формата"
    return ""


GRADE_NOTE = {
    "ru": {"A": " Пиццерия соответствует стандарту.",
           "B": " Пиццерия в целом соответствует стандарту, отклонения незначительные.",
           "C": " Это ниже стандарта и требует плана действий.",
           "D": " Зафиксировано критическое нарушение D3 — оно требует немедленной реакции."},
    "en": {"A": " The store meets the standard.",
           "B": " The store broadly meets the standard; deviations are minor.",
           "C": " This is below standard and requires an action plan.",
           "D": " A critical D3 violation was recorded and requires immediate action."},
    "tr": {"A": " Pizzacı standardı karşılamaktadır.",
           "B": " Pizzacı genel olarak standardı karşılamaktadır; sapmalar önemsizdir.",
           "C": " Bu, standardın altındadır ve eylem planı gerektirir.",
           "D": " Kritik bir D3 uygunsuzluğu tespit edildi; derhal harekete geçilmesi gerekir."},
}


#: Как письмо ссылается на пункт стандарта, когда слов аудитора нет (T248).
#: Кавычки у каждого языка свои, поэтому шаблон целиком, а не слово плюс
#: сборка. Слово здесь одно на весь продукт: подпись `item` в словаре `T`
#: («Пункт стандарта») не использовалась ни разу и снята — две копии одной
#: формулировки разъехались бы при первой правке.
#:
#: Того, что формулировки нет, письмо партнёру не объявляет: в отчёте её
#: отсутствие тоже видно только отсутствием строки, а отправителю об этом
#: говорит слой MCP (`BLANK_TEXT_FIELD`) — до отправки и внутри компании.
ITEM_REF = {
    "ru": "пункт стандарта «{q}»",
    "en": "standard item “{q}”",
    "tr": "standart maddesi “{q}”",
}

#: Строка сводки нарушений в письме и абзац про D3 — целиком, по языкам.
LETTER_COUNTS = {
    "ru": "— критических D3: {d3}, значительных D2: {d2}, незначительных D1: {d1}.",
    "en": "— {d3} critical D3, {d2} major D2, {d1} minor D1 violations.",
    "tr": "— {d3} kritik D3, {d2} önemli D2, {d1} küçük D1 uygunsuzluk.",
}
LETTER_CRITICAL = {
    "ru": "\nКритично (D3): {names}. По методике нарушение D3 обнуляет всю зону, "
          "в которой оно зафиксировано.\n\n",
    "en": "\nCritical (D3): {names}. Per our methodology a D3 violation zeroes "
          "the whole zone where it was found.\n\n",
    "tr": "\nKritik (D3): {names}. Metodolojimize göre bir D3 uygunsuzluğu, "
          "tespit edildiği bölgenin tamamını sıfırlar.\n\n",
}


def letter_text(f, qk, lang):
    """Строка записи в письме: слова аудитора, а нет их — ссылка на пункт стандарта.

    Письмо перечисляет находки по зонам, без класса и без
    структуры отчёта, поэтому формулировка пункта, поставленная сюда без
    оговорки, читается как утверждение о состоянии дел (пункты написаны в
    форме «такое-то делается по стандарту») — то есть как «всё в порядке» на
    месте нарушения. Названный пунктом, тот же текст читается тем,
    чем он является: пунктом стандарта, по которому есть отклонение. Отчёт на
    этих же данных печатает ровно столько же — пункт в заголовке нарушения и
    ни строки записи.
    """
    return recorded_text(f, qk) or ITEM_REF[lang].format(q=item_title(f, qk))


def summary_lines(res, lang, clean):
    """Сводка всех нарушений D1/D2/D3, включая D1 в письме с планом.

    В чистом письме (нет ни одного D1/D2/D3, D684) сводить нечего: пустая
    строка, а не «отклонений D1: 0» — ноль отклонений, поданный находкой, и есть
    то, от чего T128 увёл письмо идеальной проверки.
    """
    if clean:
        return ""
    c = res["counts"]
    zk = f"zone_name_{lang}"
    qk = f"question_{lang}"
    lines = [LETTER_COUNTS[lang].format(d1=c["D1"], d2=c["D2"], d3=c["D3"])]
    if res.get("scoring_model"):
        lines.append(T[lang]["process_zone_note"])
    shown = ("D1", "D2", "D3")
    by_zone = {}
    for f in res["findings"]:
        if f["level"] in shown:
            by_zone.setdefault(f[zk], []).append(f)
    for z, lst in by_zone.items():
        lines.extend(("", f"— {z}:"))
        lines.extend(f"• {letter_text(x, qk, lang)}" for x in lst)
    return "\n".join(lines)


def plan_due_date(res):
    """Срок плана действий: дата отчёта плюс plan_due_days из scoring.json.

    Заглушки `___` здесь больше нет: дату проверки валидирует `inspection_date()`
    до расчёта (T106), поэтому сюда `res` с нечитаемой датой не доходит. Пока
    заглушка была, письмо партнёру уходило с прочерком вместо срока и никто
    об этом не узнавал.
    """
    m = res["meta"]
    cl = {r["id"]: r for r in load_checklist()}
    for k, v in (res.get("info") or {}).items():
        if v and (re.search(r"план\w* действий", (cl.get(k, {}).get("question_ru") or "").lower())
                  or "action plan" in (cl.get(k, {}).get("question_en") or "").lower()):
            return str(info_field(v)["text"])
    days = int(load_cfg().get("plan_due_days", 10))
    return (inspection_date(res) + timedelta(days=days)).isoformat()


def inspection_kind(meta, lang):
    """Вид проверки словом на языке ПЕЧАТИ, а не на языке заведения проверки (T177).

    Код — сущность, слово — перевод, и подставляется он здесь. Раньше слово
    записывалось в проверку при её заведении, по языку отчёта того дня, а письмо
    на другом языке переводилось сопоставлением строк (`TYPE_EN`) с молчаливым
    возвратом исходника: за одним видом стояло два разных английских слова, и
    одно уходило партнёру.

    Проверка, заведённая до этой правки, хранит вместо кода готовое слово. На её
    собственном языке оно печатается как записано — документ не меняется ни в
    знаке. На чужом языке — отказ: подставить в английское письмо слово,
    записанное по-русски, значит повторить ровно тот дефект, ради которого всё
    затевалось, а угадать код по формулировке нельзя — формулировки правятся и
    переводятся, коды нет. Чинится одной командой, и она названа в отказе.
    """
    code = (meta.get("kind") or "").strip()
    if code:
        return kind_title(code, lang)
    word = (meta.get("type") or "").strip()
    if not word:
        return ""
    recorded = (meta.get("lang") or "ru").strip().lower()
    if recorded != lang:
        sys.exit(
            f"Вид проверки записан словом «{word}» на языке «{recorded}», а документ "
            f"собирается на «{lang}» — перевести нечем: слово это не код. "
            f"Свяжите вид проверки кодом: audit.py meta --kind КОД "
            f"(коды показывает audit.py kinds)"
        )
    return word


#: Роли информационных полей в письме и отчёте (D663): «сильные стороны» и «зоны
#: роста» пиццерии. Роль стоит у пункта методики колонкой `letter_role`, а не
#: ищется по тексту вопроса: чек-листы по странам разные, формулировки правятся и
#: переводятся, а код пункта остаётся (`plan_due_date` ищет вопрос регуляркой —
#: так делать здесь нельзя). Нет пометки ни у одного пункта — блоков нет.
FEEDBACK_ROLES = LETTER_ROLES

#: Заголовки блоков обратной связи в письме, по языкам.
LETTER_FEEDBACK = {
    "ru": {"strengths": "Что получается хорошо:", "growth": "Над чем стоит поработать:"},
    "en": {"strengths": "What is going well:", "growth": "What to work on:"},
    "tr": {"strengths": "İyi giden yönler:", "growth": "Üzerinde çalışılması gerekenler:"},
}
#: Шаблоны письма на выбор отправителя (D664).
LETTER_TEMPLATES = (1, 2)

#: Ведущая нумерация ответа аудитора («1. », «2) »). Срезается одна, в самом
#: начале: «2.5 кг» и «10 пицц» — слова аудитора, и нумерацией они не являются.
LEAD_NUMBER = re.compile(r"^\s*\d{1,2}[.)]\s*(?!\d)")


def feedback_text(v):
    """Ответ аудитора на информационное поле как есть: без пробелов по краям и без нумерации (D663)."""
    return LEAD_NUMBER.sub("", info_field(v)["text"].strip(), count=1).strip()


def feedback_lang(res, speech_lang=None):
    """Язык, на котором записана обратная связь аудитора.

    Свободный текст информационного поля записан на языке РЕЧИ аудитора
    (`speech_lang` проверки), а не на языке отчёта. Вызывающий называет его, когда
    знает (бот, база); иначе — `meta.speech_lang`, иначе язык шапки: до конца
    обхода язык отчёта равен языку чек-листа (D415).
    """
    m = res["meta"]
    raw = speech_lang or m.get("speech_lang") or m.get("lang") or "ru"
    return str(raw).strip().lower()


def feedback_parts(res, lang, speech_lang=None):
    """Обратная связь аудитора для письма и отчёта: `(блоки, не_вставлено, язык_записи)`.

    Блоки — `{роль: текст}` только для ролей, у которых есть текст. Язык записи
    не совпал с языком документа — блок НЕ подставляется молча и текст не
    переводится (D663: слова аудитора правит только он): роль уходит в
    `не_вставлено`, и вызывающий обязан сказать об этом отправителю.
    """
    roles = {}
    for r in load_checklist():
        role = r.get("letter_role") or ""
        if role:
            roles.setdefault(role, []).append(r["id"])
    recorded = feedback_lang(res, speech_lang)
    blocks, skipped = {}, []
    for role in FEEDBACK_ROLES:
        texts = [feedback_text(res["info"][qid]) for qid in roles.get(role, ()) if qid in res["info"]]
        text = "\n\n".join(x for x in texts if x)
        if not text:
            continue
        if recorded != lang:
            skipped.append(role)
        else:
            blocks[role] = text
    return blocks, skipped, recorded


def feedback_warning(skipped, recorded, lang):
    """Предупреждение отправителю: обратная связь не вставлена из-за языка. Пусто — всё вставлено."""
    if not skipped:
        return ""
    return (f"Обратная связь аудитора записана на языке «{recorded}», а документ собран на «{lang}» — "
            f"она не вставлена; добавьте перевод вручную")


def feedback_block(blocks, lang, roles):
    """Заголовки и тексты перечисленных ролей, каждый блок с пустой строкой после."""
    heads = LETTER_FEEDBACK[lang]
    return "".join(f"{heads[r]}\n{blocks[r]}\n\n" for r in roles if r in blocks)


def build_letter(res, lang, template=1, speech_lang=None, bodies=None):
    m = res["meta"]
    c = res["counts"]
    zk = f"zone_name_{lang}"
    qk = f"question_{lang}"
    clean = not any(c[level] > 0 for level in ("D1", "D2", "D3"))
    crit = ""
    d3 = [f for f in res["findings"] if f["level"] == "D3"]
    if d3:
        names = "; ".join(letter_text(f, qk, lang) + f" — {f[zk]}" for f in d3)
        crit = LETTER_CRITICAL[lang].format(names=names)
    if template not in LETTER_TEMPLATES:
        sys.exit(f"Шаблон письма «{template}» не заведён. Доступны: "
                 f"{', '.join(map(str, LETTER_TEMPLATES))}")
    blocks, _, _ = feedback_parts(res, lang, speech_lang)
    # Шаблон 1 (D664): сильные стороны сразу после оценки, зоны роста после
    # нарушений. Шаблон 2: нарушения как были, обе части — в конце, перед
    # благодарностью. Нет текста у роли — нет её блока, и письмо как прежде.
    first = template == 1
    good = feedback_block(blocks, lang, ("strengths",)) if first else ""
    growth = feedback_block(blocks, lang, ("growth",)) if first else ""
    end = "" if first else feedback_block(blocks, lang, FEEDBACK_ROLES)
    if clean:
        # Нет D1/D2/D3: сводить нечего, блок «Что отметили» не печатается (D684/D685).
        slot = "clean" if res["findings"] else "empty"
        after = growth
    else:
        slot = "plan"
        parts = [x.strip("\n") for x in (crit, growth) if x]
        after = "\n" + "\n\n".join(parts) + "\n\n" if parts else ""
    # Текст из админки (`bodies`: слот → текст на языке письма) заменяет встроенный; нет
    # его — встроенный, и письмо такое же, как до админки.
    body = (bodies or {}).get(slot) or LETTER_BODIES[slot][lang]
    if (bodies or {}).get(slot):
        bad = letter_body_problem(body)
        if bad:
            sys.exit(f"Шаблон письма «{slot}»: {bad}")
    return body.format(
        unit=m.get("unit", ""), date=fmt_date(m.get("date")),
        city=(f", {m['city']}" if m.get("city") else ""),
        type=inspection_kind(m, lang),
        grade=res["grade"], pct=f"{res['pct']:g}",
        grade_note=GRADE_NOTE[lang].get(res["grade"], ""),
        summary_lines=summary_lines(res, lang, clean), critical_block=after,
        good_block=good, end_block=end,
        plan_due=fmt_date(plan_due_date(res)))


def letter_parts(res, lang, speech_lang=None):
    """Письмо по одной проверке частями, без склейки в текст (общее письмо, D739).

    Те же слова, что в одиночном письме: строка записи — `letter_text`, обратная связь —
    `feedback_parts`, срок — `plan_due_date`. Склеивает части не движок, а общее письмо
    (`src/report/batch_letter.py`): оно ставит несколько проверок в один текст. Ничего не
    считается заново — оценка, буква и счётчики приходят из `compute`.
    """
    m = res["meta"]
    zk = f"zone_name_{lang}"
    qk = f"question_{lang}"
    c = res["counts"]
    clean = not any(c[level] > 0 for level in ("D1", "D2", "D3"))
    blocks, skipped, recorded = feedback_parts(res, lang, speech_lang)
    return {
        "unit": m.get("unit", ""), "date": m.get("date", ""), "city": m.get("city", ""),
        "auditor": m.get("auditor", ""),
        "pct": res["pct"], "grade": res["grade"],
        "counts": {level: c[level] for level in ("D1", "D2", "D3")},
        # Те же строки, что в одиночном письме: счёт нарушений и находки по зонам.
        "summary": summary_lines(res, lang, clean),
        "urgent": {level: [{"text": letter_text(f, qk, lang), "zone": f[zk]}
                           for f in res["findings"] if f["level"] == level]
                   for level in ("D3", "D2")},
        "immediately": T[lang]["immediately"],
        "feedback_heads": LETTER_FEEDBACK[lang],
        "strengths": blocks.get("strengths", ""), "growth": blocks.get("growth", ""),
        "feedback_skipped": skipped, "feedback_lang": recorded,
        "plan_due": fmt_date(plan_due_date(res)),
    }


def letter_problems(text, res):
    """Письмо уходит партнёру: пустое или без ключевых полей — это провал, не успех."""
    m = res["meta"]
    bad = []
    if not text.strip():
        bad.append("текст пустой")
    if not (m.get("unit") or "").strip():
        bad.append("не указана пиццерия")
    if not (m.get("date") or "").strip():
        bad.append("не указана дата проверки")
    if not res.get("grade"):
        bad.append("нет оценки")
    return bad


def fmt_date(s):
    """ISO-дату 2026-08-21 показываем как 21.08.2026. Не-даты возвращаем как есть."""
    try:
        return date.fromisoformat(str(s)).strftime("%d.%m.%Y")
    except (ValueError, TypeError):
        return str(s or "")


def default_name(meta, lang=None):
    """Имя файла: <Аудит|Audit> <пиццерия> - <аудитор> - <дд.мм.гггг>.pdf.

    Слово берётся по языку СОБИРАЕМОГО отчёта, а не по языку в шапке проверки:
    `--lang en` на проверке, заведённой по-русски, обязан дать английское имя,
    иначе демо, которое обязано быть англоязычным целиком, отдаёт файл с русским
    словом в имени (задача T100). Русское имя не тронуто: партнёры получают файл
    ровно с тем именем, что и раньше.
    """
    def clean(v, fallback):
        v = re.sub(r'[\\/:*?"<>|]', "-", str(v or "")).strip(" .")
        return re.sub(r"\s+", " ", v) or fallback
    effective = lang or meta.get("lang") or "ru"
    code = str(effective).lower()
    word = FILE_WORDS.get(code) or FILE_WORDS.get(code[:2], FILE_WORDS[BASE_LANG])
    parts = [word + " " + clean(meta.get("unit"), "пиццерия")]
    if meta.get("auditor"):
        parts.append(clean(meta.get("auditor"), ""))
    if meta.get("date"):
        parts.append(fmt_date(meta.get("date")))
    return " - ".join(p for p in parts if p) + ".pdf"


def report_path(out, out_dir, meta, lang):
    """Куда класть собранный отчёт.

    Раньше отчёт без `--out` ложился в рабочий каталог — то есть рядом с
    состоянием проверки, а в `examples/` ещё и рядом с эталонным отчётом того
    же имени. Ручной смоук сборки затирал эталон молча, и 02.09.2026 именно
    это и произошло: восстановить его неоткуда, `examples/` вне git (D002).
    Поэтому по умолчанию отчёт уходит в отдельный каталог `reports/` рядом с
    состоянием. Явный `--out` сильнее: человек назвал путь сам.
    """
    if out and out_dir:
        sys.exit("--out и --out-dir указаны вместе — не понять, куда класть отчёт. "
                 "--out задаёт путь целиком, --out-dir только каталог; оставьте один")
    if out:
        return out
    d = out_dir or os.path.join(state_dir(), REPORT_DIR_NAME)
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, default_name(meta, lang))


def report_lang(asked, meta):
    """Язык собираемого документа: `--lang`, иначе язык из шапки, иначе русский.

    Незнакомый язык — отказ с ненулевым кодом (T175). Раньше он молча заменялся
    русским, и вызов заканчивался нулём: письмо, запрошенное на немецком,
    приходило русским, и узнать об этом можно было, только прочитав результат.
    Опечатка в коде языка отправляла партнёру не тот документ.

    Шапка проверки проверяется наравне с аргументом, хотя язык в ней валидирует
    `init`/`meta`: состояние — обычный JSON на диске, и в расчёт приходят
    проверки, начатые до появления валидации шапки, и файлы, поправленные
    руками. Тот же довод, что и у нечитаемой даты проверки (T106).
    """
    raw = asked if asked is not None else meta.get("lang")
    lang = str(raw or "ru").strip().lower()
    if lang not in T:
        where = ("передан в --lang" if asked is not None
                 else "записан в шапке проверки; поправить: audit.py meta --lang")
        sys.exit(f"Язык «{raw}» не заведён — {where}. Доступны: {', '.join(T)}. "
                 f"Молчаливой замены на русский больше нет: партнёр получил бы "
                 f"документ не на том языке, которым его просили")
    return lang


def add_timing_args(parser):
    parser.add_argument("--started-at", help="начало проверки, ISO со смещением (D730)")
    parser.add_argument("--finished-at", help="конец проверки, ISO со смещением (D730)")
    parser.add_argument("--tz", help="IANA-зона страны пиццерии; нет — время печатается в UTC")


def main():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="cmd", required=True)
    a1 = s.add_parser("pdf"); a1.add_argument("--out"); a1.add_argument("--lang"); a1.add_argument("--photos", default="all")
    a1.add_argument("--out-dir", help="каталог для собранного отчёта; по умолчанию reports/ рядом с состоянием")
    a1.add_argument("--photo-map", help="JSON-карта «ссылка на кадр: путь к файлу»")
    a1.add_argument("--speech-lang", help="язык, на котором записана обратная связь аудитора")
    add_timing_args(a1)
    a2 = s.add_parser("letter"); a2.add_argument("--lang")
    a2.add_argument("--template", type=int, default=1,
                    help="шаблон письма (D664): 1 — сильные стороны до нарушений, зоны роста после; "
                         "2 — обе части в конце")
    a2.add_argument("--speech-lang", help="язык, на котором записана обратная связь аудитора")
    a2.add_argument("--bodies-file",
                    help="JSON {слот: текст} — тексты письма из админки вместо встроенных (D608)")
    a2.add_argument("--json", action="store_true",
                    help="отдать {text, feedback_skipped, feedback_lang} вместо голого текста")
    s.add_parser("letter-builtin")
    a4 = s.add_parser("letter-parts")
    a4.add_argument("--lang")
    a4.add_argument("--speech-lang", help="язык, на котором записана обратная связь аудитора")
    a3 = s.add_parser("html"); a3.add_argument("--out"); a3.add_argument("--lang")
    a3.add_argument("--photos", default="all")
    a3.add_argument("--speech-lang", help="язык, на котором записана обратная связь аудитора")
    a3.add_argument("--photo-map", help="JSON-карта «ссылка на кадр: путь к файлу»")
    add_timing_args(a3)
    a = p.parse_args()
    if a.cmd == "letter-builtin":
        # Встроенные тексты и подстановки — для редактора шаблона в админке, которой
        # движок нужен как единственный источник; состояние проверки не читается.
        print(json.dumps({"fields": list(LETTER_FIELDS), "bodies": LETTER_BODIES},
                         ensure_ascii=False))
        return
    st = load_state()
    # Язык проверяется до расчёта: он пришёл из командной строки, и отвечать
    # на промах разбором методики значит показать человеку не ту причину.
    lang = report_lang(a.lang, st["meta"])
    res = compute(st, load_checklist(), load_zones(), load_cfg())
    res["technical_snapshot"] = (st.get("domain") or {}).get("technical_snapshot")
    technical_file = os.environ.get("DECIMUS_TECHNICAL_SNAPSHOT")
    if technical_file:
        with open(technical_file, encoding="utf-8") as f:
            res["technical_snapshot"] = json.load(f)
    if a.cmd == "letter-parts":
        bad = letter_problems("-", res)
        if bad:
            sys.exit("Письмо не собрано: " + "; ".join(bad))
        print(json.dumps(letter_parts(res, lang, a.speech_lang), ensure_ascii=False))
        return
    if a.cmd == "letter":
        bodies = None
        if a.bodies_file:
            with open(a.bodies_file, encoding="utf-8") as f:
                bodies = json.load(f)
            if not isinstance(bodies, dict) or not all(
                    k in LETTER_BODIES and isinstance(v, str) for k, v in bodies.items()):
                sys.exit("--bodies-file: нужен JSON {слот: текст}, слоты: "
                         + ", ".join(LETTER_BODIES))
        text = build_letter(res, lang, a.template, a.speech_lang, bodies)
        bad = letter_problems(text, res)
        if bad:
            sys.exit("Письмо не собрано: " + "; ".join(bad))
        _, skipped, recorded = feedback_parts(res, lang, a.speech_lang)
        if a.json:
            print(json.dumps({"text": text, "feedback_skipped": skipped,
                              "feedback_lang": recorded}, ensure_ascii=False))
            return
        warn = feedback_warning(skipped, recorded, lang)
        if warn:
            print(warn, file=sys.stderr)
        print(text)
        return
    # Время проверки приходит флагами (бот) или уже лежит в meta (веб, `state_json`); флаг главнее.
    for key in ("started_at", "finished_at", "tz"):
        if getattr(a, key, None):
            res["meta"][key] = getattr(a, key)
    src = Photos(load_photo_map(a.photo_map) if a.photo_map else None)
    html = build_html(res, lang, a.photos, src, a.speech_lang)
    _, skipped, recorded = feedback_parts(res, lang, a.speech_lang)
    warn = feedback_warning(skipped, recorded, lang)
    if warn:
        print(warn, file=sys.stderr)
    # Промах кадра не отменяет отчёта, но обязан быть услышан: в отчёте стоит
    # видимая отметка, здесь — строка о каждом пропавшем кадре. Молча выкинуть
    # доказательство нельзя, а решать, отдавать ли такой отчёт партнёру,
    # вызывающему проще: он знает, закончена ли проверка на точке.
    for miss in src.misses:
        print(f"Кадр не найден и в отчёт не попал: {miss or '(пустая ссылка)'}", file=sys.stderr)
    if a.cmd == "html":
        if a.out:
            with open(a.out, "w", encoding="utf-8") as f:
                f.write(html)
            print(a.out)
        else:
            print(html)
        return
    out = report_path(a.out, getattr(a, "out_dir", None), st["meta"], lang)
    html_to_pdf(html, out)
    print(out)


if __name__ == "__main__":
    main()
