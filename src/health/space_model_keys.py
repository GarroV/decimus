"""Проверки ключей пространств: только состояние, без сообщений людям."""

from __future__ import annotations

import logging

import psycopg

from src.db import model_key
from src.db.config import check_environment
from src.db.errors import DbError
from src.db.pool import connection
from src.recognize.client import verify_key
from src.recognize.errors import ModelKeyRejected, ModelUnavailable

logger = logging.getLogger(__name__)


def check_one(tenant: str) -> str:
    current = model_key.snapshot(tenant)
    if current is None:
        return "none"
    try:
        if current.provider == "anthropic":
            from src.recognize.anthropic_client import verify_key as verify_anthropic
            verify_anthropic(current.value)
        else:
            verify_key(current.value)
        state = "ok"
    except ModelKeyRejected:
        state = "rejected"
    except ModelUnavailable:
        state = "unavailable"
    model_key.note_probe(tenant, state, current.at)
    return state


def check_all() -> None:
    try:
        with connection(check_environment().dsn) as conn:
            rows = conn.execute(
                "select name from vault.secrets where name like 'model_key.%'"
            ).fetchall()
        for (name,) in rows:
            try:
                check_one(str(name).removeprefix("model_key."))
            except (DbError, psycopg.Error):
                logger.warning("Проверка ключа пространства не завершена")
    except (DbError, psycopg.Error):
        logger.warning("Ключи пространств для проверки не прочитались")
