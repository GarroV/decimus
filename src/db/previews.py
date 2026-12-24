"""Сжатая копия кадра для показа в админке (D219).

Владелец 28.09: «конечно сжатое, не в максимальном качестве, а в достаточном,
чтоб было видно». С D250/D253 оригинал не хранится вовсе: выгрузка кладёт в
хранилище только эту копию, и она же единственный экземпляр кадра — навсегда
(D219; D202 и D213 про оригиналы больше ничего не удаляют, удалять нечего).
Кадры, выгруженные до D253, лежат в двух объектах (оригинал + копия).

Размер выбран так, чтобы на экране ноутбука кадр во всю ширину карточки был
чётким, а на весь срок хранения это стоило сотни килобайт, а не мегабайты:
длинная сторона 1600 px, JPEG качества 75 — типичный кадр телефона ложится в
150–400 КБ.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Any, Protocol

import pillow_heif
import psycopg
from PIL import Image, ImageOps, UnidentifiedImageError

from .config import check_environment, load_storage_settings
from .errors import DbError, StorageError
from .pool import connection
from .reach import Reach, require_reach
from .stamp import stamp_image
from .storage import S3PhotoStorage, key_of_uri

# HEIC/HEIF (iPhone) читается как обычный кадр: копия всё равно JPEG.
pillow_heif.register_heif_opener()

#: Длинная сторона копии в пикселях. Меньше — надпись на ценнике и дата на
#: маркировке перестают читаться; больше — копия приближается к оригиналу.
PREVIEW_MAX_SIDE = 1600

#: Качество JPEG копии. 75 — точка, где артефакты сжатия на фото кухни ещё не
#: видны глазом, а размер падает в разы относительно 90+.
PREVIEW_QUALITY = 75

PREVIEW_CONTENT_TYPE = "image/jpeg"


def make_preview(data: bytes, *, stamp: str | None = None) -> bytes:
    """Сжать кадр до копии для показа. Не картинка — `StorageError`, а не пустые байты.

    `stamp` — текст видимого штампа (D619, D621): вшивается в правый нижний
    угол ПОСЛЕ сжатия, чтобы размер шрифта шёл от ширины готового кадра.
    Без него кадр сжимается как есть — так читаются кадры для модели и проверка
    «это изображение», и так кладутся кадры исторической загрузки.

    Поворот по EXIF применяется ДО сжатия: телефон пишет кадр боком и
    помечает, как его повернуть, а сохранённая без метки копия легла бы боком.
    """
    try:
        with Image.open(io.BytesIO(data)) as исходный:
            кадр = ImageOps.exif_transpose(исходный).convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise StorageError(f"Кадр не читается как изображение ({type(exc).__name__})") from exc
    кадр.thumbnail((PREVIEW_MAX_SIDE, PREVIEW_MAX_SIDE), Image.Resampling.LANCZOS)
    if stamp:
        кадр = stamp_image(кадр, stamp)
    выход = io.BytesIO()
    кадр.save(выход, format="JPEG", quality=PREVIEW_QUALITY, optimize=True, progressive=True)
    return выход.getvalue()


# ── Чтение для админки ─────────────────────────────────────────────────────
#
# Охват проверяется присоединением проверки и её точки: у `photos` своей
# колонки пространства нет, и запрос без этого отдал бы кадр чужого
# пространства по угаданному идентификатору (#340). Убранные кадры (`purged_at`, D089) не
# показываются — их в хранилище уже нет.
#
# Кадры записи берутся ВСЕ, а не только с копией: запись, у которой кадры
# были, но показать их нечем (убраны при снятии, не прочитались как
# изображение, ещё не выгружены), иначе выглядела бы записью без фото.
_PREVIEWS_OF_INSPECTION_SQL = """
select p.finding_id, p.id, (p.preview_path is not null and p.purged_at is null) as shown
from photos p
join inspections i on i.id = p.inspection_id
join units u on u.id = i.unit_id
where p.inspection_id = %(id)s and p.finding_id is not null
  and (%(tenants)s::text[] is null or i.tenant_code = any(%(tenants)s))
  and (%(countries)s::text[] is null or u.country = any(%(countries)s))
order by p.created_at, p.id
"""

_INFO_PREVIEWS_OF_INSPECTION_SQL = """
select answer.code, p.id, (p.preview_path is not null and p.purged_at is null) as shown
from photos p
join inspection_info answer on answer.id = p.info_id and answer.inspection_id = p.inspection_id
join inspections i on i.id = p.inspection_id
join units u on u.id = i.unit_id
where p.inspection_id = %(id)s
  and (%(tenants)s::text[] is null or i.tenant_code = any(%(tenants)s))
  and (%(countries)s::text[] is null or u.country = any(%(countries)s))
order by p.created_at, p.id
"""

_PREVIEW_PATH_SQL = """
select p.preview_path
from photos p
join inspections i on i.id = p.inspection_id
join units u on u.id = i.unit_id
where p.id = %(photo)s and p.inspection_id = %(id)s
  and (%(tenants)s::text[] is null or i.tenant_code = any(%(tenants)s))
  and (%(countries)s::text[] is null or u.country = any(%(countries)s))
  and p.preview_path is not null and p.purged_at is null
"""


def _read(sql: str, params: dict[str, object]) -> list[tuple[Any, ...]]:
    settings = check_environment()
    try:
        with connection(settings.dsn) as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()
    except psycopg.Error as exc:
        raise DbError(f"Не удалось прочитать кадры проверки ({type(exc).__name__})") from exc


@dataclass(frozen=True)
class FindingShots:
    """Кадры одной записи: какие можно показать и сколько показать нечем."""

    shown: tuple[str, ...]
    missing: int


@dataclass(frozen=True)
class ReportPhoto:
    """Неизменяемый источник кадра для PDF, включая информационные поля."""

    id: str
    finding_n: int | None
    info_code: str | None
    storage_path: str | None
    preview_path: str | None
    technical_key: str | None = None


_REPORT_PHOTOS_SQL = """
select p.id, f.n, answer.code, p.storage_path, p.preview_path, p.technical_key
from photos p
join inspections i on i.id = p.inspection_id
join units u on u.id = i.unit_id
left join findings f on f.id = p.finding_id
left join inspection_info answer on answer.id = p.info_id
where p.inspection_id = %(id)s and p.purged_at is null
  and (%(tenants)s::text[] is null or i.tenant_code = any(%(tenants)s))
  and (%(countries)s::text[] is null or u.country = any(%(countries)s))
order by p.created_at, p.id
"""


def report_photos(inspection_id: str, *, reach: Reach) -> tuple[ReportPhoto, ...]:
    """Источники всех активных кадров видимой проверки; снятые кадры не возвращаются."""
    return tuple(
        ReportPhoto(
            str(row[0]),
            int(row[1]) if row[1] is not None else None,
            str(row[2]) if row[2] is not None else None,
            str(row[3]) if row[3] is not None else None,
            str(row[4]) if row[4] is not None else None,
            str(row[5]) if len(row) > 5 and row[5] is not None else None,
        )
        for row in _read(_REPORT_PHOTOS_SQL, {"id": inspection_id, **require_reach(reach).params()})
    )


def finding_previews(inspection_id: str, *, reach: Reach) -> dict[str, FindingShots]:
    """Кадры по записям: идентификатор записи → показываемые кадры по порядку и
    число кадров без копии. Запись без единого кадра в словарь не попадает."""
    return _group_previews(
        _read(_PREVIEWS_OF_INSPECTION_SQL, {"id": inspection_id, **require_reach(reach).params()})
    )


def info_previews(inspection_id: str, *, reach: Reach) -> dict[str, FindingShots]:
    """Все кадры информационных ответов одной видимой проверки, по коду ответа."""
    return _group_previews(
        _read(
            _INFO_PREVIEWS_OF_INSPECTION_SQL, {"id": inspection_id, **require_reach(reach).params()}
        )
    )


def technical_previews(inspection_id: str, *, reach: Reach) -> dict[str, FindingShots]:
    """Technical frames use the same inspection reach and existing photo route."""
    sql = _PREVIEWS_OF_INSPECTION_SQL.replace("p.finding_id", "p.technical_key")
    return _group_previews(_read(sql, {"id": inspection_id, **require_reach(reach).params()}))


def _group_previews(rows: list[tuple[Any, ...]]) -> dict[str, FindingShots]:
    показать: dict[str, list[str]] = {}
    нечем: dict[str, int] = {}
    for owner, photo_id, shown in rows:
        запись = str(owner)
        показать.setdefault(запись, [])
        if shown:
            показать[запись].append(str(photo_id))
        else:
            нечем[запись] = нечем.get(запись, 0) + 1
    return {
        запись: FindingShots(shown=tuple(кадры), missing=нечем.get(запись, 0))
        for запись, кадры in показать.items()
    }


def finding_frames(inspection_id: str, n: int, *, tenant: str) -> tuple[str, ...]:
    """Кадры с копией записи `n` проверки своего пространства, по порядку; нет записи — пусто.

    Для замены кадров загрузки (D627): веб по ссылке-токену не вошёл человеком, у него
    есть только пространство из токена. Складывается из двух читающих запросов, своих
    SQL здесь нет.
    """
    from .queries import get_inspection
    from .reach import own_reach

    reach = own_reach(tenant)
    detail = get_inspection(inspection_id, reach=reach, include_on_review=True)
    запись = next((f for f in detail.findings if f.n == n), None) if detail else None
    if запись is None:
        return ()
    return finding_previews(inspection_id, reach=reach).get(запись.id, FindingShots((), 0)).shown


def preview_bytes(
    inspection_id: str, photo_id: str, *, reach: Reach, storage: PreviewReader | None = None
) -> bytes | None:
    """Сжатая копия кадра проверки из охвата читающего — или `None`, если её нет."""
    строки = _read(
        _PREVIEW_PATH_SQL, {"id": inspection_id, "photo": photo_id, **require_reach(reach).params()}
    )
    if not строки:
        return None
    store = storage if storage is not None else S3PhotoStorage(load_storage_settings())
    data = store.get(key_of_uri(str(строки[0][0])))
    if not data:
        raise StorageError(f"Хранилище отдало пустой объект вместо копии кадра {photo_id}")
    return data


class PreviewReader(Protocol):
    """Чтение объекта из хранилища — всё, что нужно показу копии."""

    def get(self, key: str) -> bytes: ...
