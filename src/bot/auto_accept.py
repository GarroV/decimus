"""Приёмка после сохранения завершённого обхода; общая для бота и мини-аппа."""

from __future__ import annotations

from src.db import accept, auto_accept, queries
from src.db.errors import AcceptError
from src.db.reach import reach_of
from src.domain.config import Settings
from src.domain.run_options import auto_accept_requested
from src.report import letters, plan_terms


def complete(inspection_id: str, chat_id: int, settings: Settings | None) -> bool:
    """Исполнить личный выбор через обычную приёмку с её замками и экшн-планом."""
    if settings is None or not auto_accept_requested(chat_id, settings):
        return False
    request = auto_accept.requested(inspection_id, chat_id)
    if request is None:
        raise AcceptError("Автоматическая приёмка отложена: нет действующей привязки автора")
    if request.accepted:
        return False
    reach = reach_of(request.tenant)
    terms = plan_terms.provider(
        lambda ident: queries.get_inspection(ident, reach=reach, include_on_review=True),
        papers=letters.sources(),
    )
    try:
        accept.accept_inspection(
            inspection_id, tenant=request.tenant, actor=f"auto:{request.login}", terms=terms
        )
    except AcceptError as exc:
        if exc.code == "accept_already":
            return False
        raise
    return True
