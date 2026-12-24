"""Какие загрузки рейтингов показывать как действующие (backlog#2332, D464).

Общая таблица контроля («база рейтингов», `base-*`) заменила прежние выгрузки и ручные
файлы; те остались запасным путём. Выгрузка, которую не грузили с тех пор, как таблица
отработала в последний раз, — не сломавшийся источник, а снятый с работы: показывать её
в «когда обновлялось» как упавшую нельзя. Ручная загрузка после таблицы снова считается.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from .model import (
    BASE_FORMATS,
    FORMAT_RKO_EVALUATIONS,
    FORMAT_RKO_VIOLATIONS,
    FORMAT_RS_CHECKUPS,
    FORMAT_SHEET_SCORES,
)

#: Форматы, которые заменила цепочка `base-*`: файлы, а не листы таблицы контроля.
SUPERSEDED_FORMATS = (
    FORMAT_RKO_EVALUATIONS,
    FORMAT_RKO_VIOLATIONS,
    FORMAT_RS_CHECKUPS,
    FORMAT_SHEET_SCORES,
)


def current_loads(loaded: Mapping[str, datetime]) -> dict[str, datetime]:
    """Формат → время последней загрузки без заменённых форматов, давно не грузившихся."""
    table_at = max((loaded[f] for f in BASE_FORMATS if f in loaded), default=None)
    if table_at is None:
        return dict(loaded)
    return {
        fmt: at for fmt, at in loaded.items() if fmt not in SUPERSEDED_FORMATS or at >= table_at
    }
