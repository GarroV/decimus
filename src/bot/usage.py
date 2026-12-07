"""Учёт расхода модели в боте (D537): чья проверка стоит за вызовом.

Кто спрашивает (учётка, Telegram ID, пространство), ставит мидлварь доступа на весь
апдейт (`access.py`). Проверку — личность `run_id` чата и подпись «пиццерия · дата» —
достраивает этот модуль в тех местах, где зовётся модель и известен `chat_id`: бот не
держит проверку в базе до сдачи, и `run_id` — единственное, чем её можно назвать.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager

from src.domain import get_state
from src.domain.model_usage import current_scope, usage_scope

logger = logging.getLogger(__name__)


@contextmanager
def chat_usage(chat_id: int) -> Iterator[None]:
    """Вызовы модели внутри блока учитываются за проверкой этого чата.

    Уже названная проверка (веб знает номер в базе) не перетирается. Нечитаемое
    состояние чата не подменяется догадкой: без доверенного пространства
    платный вызов будет отклонён провайдерной границей.
    """
    if current_scope().inspection_ref is not None and current_scope().tenant is not None:
        yield
        return
    ref = current_scope().inspection_ref
    label = current_scope().inspection_label
    tenant = current_scope().tenant
    try:
        state = get_state(chat_id)
        if state is not None:
            tenant = state.tenant
            if ref is None:
                ref = state.run_id or None
                label = " · ".join(x for x in (state.unit, state.date) if x) or None
    except Exception:
        logger.warning("расход модели: проверка чата не определена", exc_info=True)
    with usage_scope(tenant=tenant, inspection_ref=ref, inspection_label=label):
        yield
