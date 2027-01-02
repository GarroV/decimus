"""Настройки разбора. Имя модели — параметр, никогда не константа в коде.

Смена провайдера или модели должна быть правкой `.env`, а не рефакторингом
(решение D010). Поэтому всё, что относится к вызову, собрано здесь, а сам вызов
живёт в единственном модуле `client.py`.

Значения по умолчанию заданы для тех параметров, у которых есть осмысленный
дефолт (модель, таймаут, пороги). Ключ по умолчанию не подставляется: без него
разбор обязан честно сказать, что не работает, а не молча вернуть пустоту.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass, field

from src.db import model_key
from src.db.errors import DbError
from src.domain.model_usage import current_scope
from src.domain.tenants import HQ_TENANT, canonical_tenant

from .errors import ModelScopeMissing, RecognizeConfigError, SpaceModelUnavailable

logger = logging.getLogger(__name__)


def model_tenant() -> str:
    """Пространство задаёт доверенная дверь; платный вызов без него запрещён."""
    tenant = canonical_tenant(current_scope().tenant or "")
    if not tenant:
        logger.error("Вызов модели отклонён: не определено пространство")
        raise ModelScopeMissing(
            "Не определено пространство проверки. / Inspection space is unavailable."
        )
    return tenant


MODEL_VAR = "RECOGNIZE_MODEL"
TRANSCRIBE_MODEL_VAR = "RECOGNIZE_TRANSCRIBE_MODEL"
MERGE_MODEL_VAR = "RECOGNIZE_MERGE_MODEL"
REASONING_EFFORT_VAR = "RECOGNIZE_REASONING_EFFORT"
API_KEY_VAR = "OPENAI_API_KEY"
TIMEOUT_VAR = "RECOGNIZE_TIMEOUT"
MIN_CONFIDENCE_VAR = "RECOGNIZE_MIN_CONFIDENCE"
MAX_CANDIDATES_VAR = "RECOGNIZE_MAX_CANDIDATES"
FFMPEG_VAR = "FFMPEG_BIN"

#: Флагман линейки — решение D013. Дешёвая модель экономит 93 цента на проверке,
#: которая занимает у человека четыре часа; цена ошибки несопоставима. Выбор
#: подтверждён замером на боевых данных — таблица в `docs/furca/blocks/recognize.md`.
DEFAULT_MODEL = "gpt-5.6-sol"

#: Транскрипция голосовых — решение D008.
DEFAULT_TRANSCRIBE_MODEL = "gpt-4o-mini-transcribe"

#: Сведение комментария записи, когда к ней лёг ещё один кадр (#443, D247):
#: прежний текст и новые слова аудитора — в одну фразу. Задача текстовая и
#: короткая, картинок в ней нет, поэтому владелец просил дешёвую модель, а не
#: флагман. Самая дешёвая текстовая модель провайдера по его каталогу на
#: 30.09.2026 (developers.openai.com/api/docs/models): $0.1 / $0.5 за 1M токенов.
DEFAULT_MERGE_MODEL = "gpt-6-luna"

#: Глубина рассуждения модели разбора (`reasoning.effort`, #1267, D646). Значения
#: `gpt-5.6-sol` — по документации провайдера (developers.openai.com/api/docs/models/
#: gpt-5.6-sol, 26.10.2026): none, low, medium, high, xhigh, max; умолчание провайдера —
#: medium, и именно на нём разбор работал до #1267 (параметр не передавался).
#: Умолчание — `low`: замер на стенде точности (три прогона на вариант, 31 кадр) точности
#: не потерял и сократил ответ; цифры и оговорки — `docs/05-calibration.md`. `none` на том
#: же наборе точность роняет (77% против 87–97%), поэтому умолчанием не стал.
#: `default` — не передавать параметр вовсе (глубину выберет провайдер).
REASONING_EFFORTS = ("none", "low", "medium", "high", "xhigh", "max")
REASONING_PROVIDER_DEFAULT = "default"
DEFAULT_REASONING_EFFORT = "low"

DEFAULT_TIMEOUT = 90.0

#: Ниже этого — предложение показывается, но помечается «нужен человек».
#: Разведка дала 0.55 там, где правильного кода в перечне не было, и 0.99 там,
#: где он был: уверенность различает эти случаи и потому используется как сигнал.
DEFAULT_MIN_CONFIDENCE = 0.6

#: Больше пяти кнопок аудитор на телефоне не разберёт — контракт блока.
DEFAULT_MAX_CANDIDATES = 5

#: Язык формулировок и текста пунктов по умолчанию. Параметр, а не константа
#: смысла: у проверки язык отчёта хранится отдельно от языка интерфейса и языка
#: речи (принцип проекта «язык — параметр»), это лишь запасное значение, когда
#: вызывающий код его не передал.
DEFAULT_LANG = "ru"

#: «Проверки нет» — законное значение `chat_id` там, где справочники и карта
#: слов читаются вне выезда: замеры по выгрузкам `examples/`, команды методики
#: MCP, справочники до начала проверки. Правильный ответ там — действующий
#: каталог, и сказать это надо вслух.
#:
#: Умолчанием это НЕ является и становиться не должно (T226): `chat_id` во всём
#: блоке обязателен, потому что молчаливый откат на действующую методику и есть
#: тот дефект, ради которого всё делается. Забытый параметр обязан не
#: собираться, а «проверки нет» — быть названо. Приём взят у `src/bot/zones.py`
#: (T225), где та же константа стоила блоку десяти упавших тестов замера, пока
#: разница между двумя случаями не была названа явно.
NO_CHAT: int | None = None


@dataclass(frozen=True)
class RecognizeSettings:
    """Разобранное окружение блока разбора."""

    model: str
    transcribe_model: str
    api_key: str = field(repr=False)
    timeout: float
    min_confidence: float
    max_candidates: int
    ffmpeg: str
    #: С умолчанием, а не обязательным полем: настройки собирают и тесты, и
    #: замеры, и сведению комментария (#443) они не нужны.
    merge_model: str = DEFAULT_MERGE_MODEL
    #: Пусто — параметр в запрос не передаётся (глубину выберет провайдер).
    reasoning_effort: str = DEFAULT_REASONING_EFFORT
    provider: str = "openai"
    key_owner: str = "hq"
    bound_tenant: str | None = None
    connection_id: str | None = None


def _number(env: Mapping[str, str], name: str, default: float) -> float:
    raw = (env.get(name) or "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise RecognizeConfigError(
            f"Переменная {name} должна быть числом, а в окружении «{raw}». "
            f"Молчаливый откат на {default} означал бы, что разбор работает не на тех "
            f"настройках, которые человек задал"
        ) from exc


def _reasoning_effort(env: Mapping[str, str]) -> str:
    raw = (env.get(REASONING_EFFORT_VAR) or "").strip().lower()
    if not raw:
        return DEFAULT_REASONING_EFFORT
    if raw == REASONING_PROVIDER_DEFAULT:
        return ""
    if raw not in REASONING_EFFORTS:
        raise RecognizeConfigError(
            f"Переменная {REASONING_EFFORT_VAR} должна быть одной из "
            f"{', '.join((*REASONING_EFFORTS, REASONING_PROVIDER_DEFAULT))} или пустой, а в "
            f"окружении «{raw}». Молчаливый откат на умолчание означал бы, что разбор "
            f"работает не на той глубине рассуждения, которую человек задал"
        )
    return raw


def resolve_api_key(env: Mapping[str, str] | None = None) -> str:
    """Ключ доверенного пространства; явный env — изолированный тестовый источник.

    Свой ключ имеет приоритет. Отказ его чтения запрещает вызов; ключ УК
    доступен партнёру только по явному разрешению главного администратора.
    """
    if env is not None:
        return (env.get(API_KEY_VAR) or "").strip()
    try:
        return model_key.effective(model_tenant()).value
    except DbError:
        raise SpaceModelUnavailable(
            "Ключ пространства недоступен. Обратитесь к администратору пространства. / "
            "The space API key is unavailable. Contact your space administrator."
        ) from None


def load_recognize_settings(env: Mapping[str, str] | None = None) -> RecognizeSettings:
    """Собрать настройки доверенного пространства; отсутствие допуска — отказ до API."""
    src = os.environ if env is None else env
    if env is None:
        try:
            tenant = model_tenant()
            credential = model_key.effective(tenant)
        except DbError:
            raise SpaceModelUnavailable(
                "Подключите действующий ключ OpenAI в настройках пространства. / "
                "Connect a valid OpenAI API key in your space settings."
            ) from None
        api_key, key_owner = credential.value, credential.owner
    else:
        api_key, key_owner = resolve_api_key(env), "hq"
        tenant = None
    return RecognizeSettings(
        model=(src.get(MODEL_VAR) or "").strip() or DEFAULT_MODEL,
        transcribe_model=(src.get(TRANSCRIBE_MODEL_VAR) or "").strip() or DEFAULT_TRANSCRIBE_MODEL,
        api_key=api_key,
        key_owner=key_owner,
        provider=credential.provider if env is None else "openai",
        bound_tenant=tenant,
        connection_id=credential.connection_id if env is None else None,
        timeout=_number(src, TIMEOUT_VAR, DEFAULT_TIMEOUT),
        min_confidence=_number(src, MIN_CONFIDENCE_VAR, DEFAULT_MIN_CONFIDENCE),
        max_candidates=int(_number(src, MAX_CANDIDATES_VAR, DEFAULT_MAX_CANDIDATES)),
        ffmpeg=(src.get(FFMPEG_VAR) or "").strip() or "ffmpeg",
        merge_model=(src.get(MERGE_MODEL_VAR) or "").strip() or DEFAULT_MERGE_MODEL,
        reasoning_effort=_reasoning_effort(src),
    )


def authorize(settings: RecognizeSettings) -> None:
    """Перепроверить пространство и допуск перед платным вызовом уже собранных настроек."""
    tenant = model_tenant()
    if settings.bound_tenant is None:
        # Явно собранные настройки — шов служебного тестового клиента.
        return
    if settings.bound_tenant != tenant:
        raise ModelScopeMissing("Пространство ключа изменилось. / Key space has changed.")
    if settings.connection_id:
        import hmac

        from src.db import model_connections

        try:
            if (
                settings.key_owner == "hq"
                and tenant != HQ_TENANT
                and (
                    not model_key.access(tenant).active_hq
                    or model_connections.rows(tenant) is not None
                )
            ):
                raise SpaceModelUnavailable("HQ funding unavailable")
            value, row = model_connections.credential(
                HQ_TENANT if settings.key_owner == "hq" else tenant, settings.connection_id
            )
        except DbError:
            raise SpaceModelUnavailable("Connection state unavailable") from None
        if row.provider != settings.provider or not hmac.compare_digest(value, settings.api_key):
            raise SpaceModelUnavailable("Connection changed; retry")
        return
    if settings.key_owner == "space":
        try:
            current = model_key.effective(tenant)
        except DbError:
            raise SpaceModelUnavailable("Space key unavailable") from None
        import hmac

        if (
            current.owner != "space"
            or current.provider != settings.provider
            or not hmac.compare_digest(current.value, settings.api_key)
        ):
            raise SpaceModelUnavailable("Space key changed; retry")
    if tenant != HQ_TENANT and settings.key_owner == "hq":
        try:
            allowed = model_key.access(tenant).active_hq
        except DbError:
            allowed = False
        if not allowed:
            raise SpaceModelUnavailable(
                "Пилот на ключе УК недоступен. Подключите собственный ключ OpenAI. / "
                "Company funding is unavailable. Connect your own OpenAI key."
            )
