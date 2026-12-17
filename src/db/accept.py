"""Приёмка проверки вручную или по истечении 72 часов вычитки.

Обычная приёмка сериализует изменения, фиксирует технический снимок и
создаёт запрос экшн-плана согласно действующим настройкам. Ранняя приёмка
не закрывает оставшееся окно правок. Повторная приёмка не меняет запись."""

from __future__ import annotations

import logging
from typing import Any

import psycopg

from src.domain.errors import ConfigError as DomainConfigError

from .action_plans import open_auto_request, today
from .config import load_retraction_settings
from .duplicates import find_duplicate
from .errors import AcceptError, ActionPlanError, ConfigError
from .models import UPLOADED_ORIGINS
from .plan_rows import TermsProvider
from .pool import connection
from .queries import _require_inspection_id, _require_tenant

logger = logging.getLogger(__name__)

_SELECT_HEAD_SQL = """
select status, retracted_at, origin, unit_id::text
from inspections
where id = %(id)s and tenant_code = %(tenant)s
for update
"""

# Условие `status = 'draft'` не украшение: подтвердить можно только ждущую, и
# число затронутых строк ниже проверяется, а не считается заведомо единицей.
_ACCEPT_SQL = """
update inspections
set status = 'finalized', accepted_at = now(), accepted_by = %(actor)s
where id = %(id)s and tenant_code = %(tenant)s and status = 'draft' and retracted_at is null
"""


def accept_inspection(
    inspection_id: str,
    *,
    tenant: str,
    actor: str,
    terms: TermsProvider | None = None,
    allow_duplicate: bool = False,
    require_review_deadline: bool = False,
) -> None:
    """Подтвердить проверку на приёмке.

    Отказ — `AcceptError` с объяснением: нет проверки, она уже принята,
    отклонена, не назван подтверждающий. `terms` — дни и формулировки записей от
    движка для строк экшн-плана (`plan_rows.TermsProvider`): их даёт вызывающий,
    блок `db` движок не зовёт; без них запрос плана заводится без строк.
    Загруженная проверка, повторяющая принятую той же точки с другой датой, —
    отказ `accept_duplicate` (#1635), если человек не подтвердил `allow_duplicate`.
    """
    ident = _require_inspection_id(inspection_id)
    tenant_code = _require_tenant(tenant)
    автор = (actor or "").strip()
    if not автор:
        raise AcceptError(
            "Не назван подтверждающий. Подтверждение подписывается (D199): без имени "
            "принятая проверка неотличима от принятой никем"
        )
    settings = load_retraction_settings()
    try:
        with connection(settings.dsn) as conn:
            происхождение = _apply(
                conn, ident, tenant_code, автор, allow_duplicate, require_review_deadline
            )
            # Загруженная задним числом проверка (текущая или историческая,
            # D334) запроса экшн-плана не открывает и никому ничего не шлёт
            # (D310): проверка трёхлетней давности не может требовать от
            # партнёра план сегодня. Решает
            # строка базы, а не вызывающий, поэтому подтверждение из веба
            # («Ждут приёмки») и из MCP ведут себя одинаково, а переписать
            # происхождение не даёт триггер `inspections_origin_fixed` (0038).
            if происхождение not in UPLOADED_ORIGINS:
                _open_plan_request(conn, ident, автор, terms)
            conn.commit()
    except AcceptError:
        raise
    except psycopg.Error as exc:
        # Тип, а не текст драйвера: в тексте бывает адрес базы, а отказ
        # печатается на карточке.
        raise AcceptError(
            f"Подтвердить проверку {ident} не удалось ({type(exc).__name__}). Проверка "
            f"осталась на приёмке"
        ) from exc


def _apply(
    conn: psycopg.Connection[Any],
    ident: str,
    tenant: str,
    автор: str,
    allow_duplicate: bool,
    require_review_deadline: bool = False,
) -> str:
    """Перевести ждущую в принятые; вернуть происхождение проверки (0038)."""
    with conn.cursor() as cur:
        cur.execute(_SELECT_HEAD_SQL, {"id": ident, "tenant": tenant})
        шапка = cur.fetchone()
        if шапка is None:
            raise AcceptError(
                f"Проверки {ident} у арендатора {tenant} нет — подтверждать нечего",
                code="inspection_not_found",
            )
        статус, отклонена, происхождение, unit_id = шапка
        if отклонена is not None:
            raise AcceptError(
                f"Проверка {ident} отклонена — отклонённую не подтверждают",
                code="accept_rejected",
            )
        if статус != "draft":
            raise AcceptError(
                f"Проверка {ident} уже принята — подтверждать второй раз нечего",
                code="accept_already",
            )
        if require_review_deadline:
            cur.execute(
                "select origin='field' and revision_deadline_at <= clock_timestamp() "
                "from inspections where id=%s",
                (ident,),
            )
            due = cur.fetchone()
            if not due or not due[0]:
                raise AcceptError("Review deadline has not elapsed", code="accept_not_due")
        # Разные черновики одной точки имеют разные row locks. Сериализуем
        # весь переход в finalized: импорт должен видеть и одновременно
        # принимаемый обход. Следующий запрос READ COMMITTED увидит его commit.
        cur.execute(
            "select pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"decimus.accept.unit:{tenant}:{unit_id}",),
        )
        if происхождение in UPLOADED_ORIGINS and not allow_duplicate:
            _refuse_duplicate(cur, ident)
        from .technical import freeze_review

        freeze_review(cur, ident, tenant)
        cur.execute(_ACCEPT_SQL, {"id": ident, "tenant": tenant, "actor": автор})
        if cur.rowcount != 1:
            raise AcceptError(
                f"Проверку {ident} подтвердить не удалось: обновлено строк — {cur.rowcount}, "
                f"ожидалась одна. Так выглядит отказ построчной политики: подключение "
                f"обязано идти под ролью администратора истории"
            )
    return str(происхождение)


def _refuse_duplicate(cur: Any, ident: str) -> None:
    """Отказ, если загруженная проверка повторяет принятую с другой датой (#1635)."""
    найденная = find_duplicate(cur, ident)
    if найденная is None:
        return
    другая, дата = найденная
    raise AcceptError(
        f"Проверка {ident} слово в слово повторяет принятую проверку {другая} от "
        f"{дата.isoformat()} той же точки: те же записи и та же оценка. Если дата в "
        f"{другая} неверна — перенесите её (move_inspection), а этот черновик "
        f"удалите; если это правда другой визит — подтвердите ещё раз с "
        f"confirm_duplicate=true",
        code="accept_duplicate",
    )


def _open_plan_request(
    conn: psycopg.Connection[Any], ident: str, автор: str, terms: TermsProvider | None
) -> None:
    """Запрос плана при любом D1/D2/D3 — в ТОЙ ЖЕ транзакции, что подтверждение.

    Проверка не может оказаться принятой без запроса, которого ждёт партнёр,
    поэтому сбой запроса — отказ подтверждения. Срок читает сама
    `open_auto_request` из методики (`plan_due_days`, D617) и только когда запрос
    нужен: кривая методика не мешает принять проверку без D1/D2/D3. Подробности
    сбоя — в журнал, на карточку — понятный отказ без текста драйвера.
    """
    try:
        with conn.cursor() as cur:
            open_auto_request(cur, ident, actor=автор, on=today(), terms=terms)
    except (ActionPlanError, ConfigError, DomainConfigError, psycopg.Error) as exc:
        logger.error("запрос экшн-плана по проверке %s не завёлся: %r", ident, exc)
        raise AcceptError(
            f"Проверка {ident} не подтверждена: в ней есть нарушение D1, D2 или D3, и вместе с ней "
            f"должен завестись запрос экшн-плана, а он не завёлся. Проверка осталась на "
            f"приёмке; причина записана в журнал",
            code="accept_plan_failed",
        ) from exc
