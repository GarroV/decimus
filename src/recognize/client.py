"""T031: единственное место, где блок разговаривает с провайдером модели.

Решение D010: «вызов изолируется за одной функцией, чтобы смена провайдера была
правкой конфига». Поэтому `openai` импортируется только здесь; всё остальное в
блоке работает со словарями и знать про провайдера не обязано.

Любой отказ — сеть, ключ, лимит, таймаут, испорченный JSON — превращается в
`ModelUnavailable`. Проверку это не роняет: бот уходит на ручной выбор пункта
кнопками (задача T034).
"""

from __future__ import annotations

import base64
import json
import os
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, cast

from openai import AuthenticationError, OpenAI, OpenAIError, PermissionDeniedError
from openai.types.responses import (
    EasyInputMessageParam,
    ResponseInputImageParam,
    ResponseInputMessageContentListParam,
    ResponseInputTextParam,
    ResponseTextConfigParam,
)
from openai.types.responses.response_format_text_json_schema_config_param import (
    ResponseFormatTextJSONSchemaConfigParam,
)

from src.db import model_key, model_usage
from src.domain.model_usage import KIND_RECOGNIZE, build_call

from .config import RecognizeSettings, authorize, model_tenant
from .errors import ModelKeyRejected, ModelUnavailable, SpaceModelUnavailable
from .provider_errors import safe_provider_error
from .spend_cap import ensure_within_cap, note_call
from .timing import measure

#: Имя схемы в запросе. Провайдеру оно нужно, на содержание не влияет.
SCHEMA_NAME = "audit_suggestions"

#: Кадр отдаётся провайдеру как есть, разрешение выбирает он сам. Замер на
#: боевом кадре: `detail=low` на флагмане стоит 315 токенов входа против 1463 у
#: `auto`, но срезает ровно ту мелочь, ради которой кадр и смотрят, — нагар под
#: лентой печи от целого металла отличается на увеличении.
IMAGE_DETAIL: Literal["auto"] = "auto"


@dataclass(frozen=True)
class ModelAnswer:
    """Разобранный ответ модели и расход на запрос."""

    payload: dict[str, Any]
    usage: dict[str, int] = field(default_factory=dict)


def _new_client(settings: RecognizeSettings) -> OpenAI:
    """Клиент провайдера. Отдельная функция — шов, которым тесты подменяют вызов."""
    if not settings.api_key:
        raise ModelUnavailable(
            "Не задан ключ модели (экран «Подключения» или OPENAI_API_KEY). "
            "Разбор комментариев не работает, "
            "проверка продолжается ручным выбором пункта"
        )
    return OpenAI(api_key=settings.api_key, timeout=settings.timeout, max_retries=0)


#: Проверка ключа — один дешёвый вызов (перечень моделей), без повторов.
VERIFY_TIMEOUT = 15.0

#: Потолок выхода одного разбора, токенов, вместе с рассуждением модели (#784).
#: Ответ по схеме — десятки токенов (замер #221: 64), рассуждение — сотни;
#: потолок с запасом на порядок и только против разгона стоимости. Упёрся —
#: ответ обрезан и отказ, а не полуразобранный JSON.
MAX_OUTPUT_TOKENS = 8000


def verify_key(api_key: str) -> None:
    """Один вызов провайдера с этим ключом: принят — тихо, иначе отказ.

    `ModelKeyRejected` — провайдер ключ не принял; `ModelUnavailable` — проверить не удалось
    (сеть, лимит, сбой провайдера). Ни ключа, ни текста ответа провайдера в отказе нет.
    """
    client = OpenAI(api_key=api_key, timeout=VERIFY_TIMEOUT, max_retries=0)
    try:
        client.models.list()
    except (AuthenticationError, PermissionDeniedError):
        raise ModelKeyRejected("Провайдер не принял ключ модели") from None
    except OpenAIError as exc:
        raise ModelUnavailable(
            f"Не удалось проверить ключ модели ({safe_provider_error(exc)})"
        ) from None


#: Явная точка кэша провайдера (GPT-5.6 и новее, документация prompt-caching, 26.10.2026):
#: всё до неё — инструкции, схема, постоянная часть вопроса — записывается в кэш и
#: читается следующими запросами. Неявная точка стоит в конце сообщения целиком, и общий
#: кусок с разным хвостом так не переиспользуется (#1267). SDK 2.9 полей не знает —
#: уходят словарём.
CACHE_BREAKPOINT: dict[str, str] = {"mode": "explicit"}
CACHE_OPTIONS: dict[str, Any] = {"mode": "explicit"}


def _content(
    question: str, photos: Sequence[bytes], cached_prefix: str = ""
) -> ResponseInputMessageContentListParam:
    """Текст вопроса и кадры. `cached_prefix` — начало `question`, за которым ставится
    точка кэша: постоянная часть первой, меняющаяся после неё."""
    content: ResponseInputMessageContentListParam = []
    if cached_prefix and question.startswith(cached_prefix) and question != cached_prefix:
        head = ResponseInputTextParam(type="input_text", text=cached_prefix)
        head_extra: dict[str, Any] = {"prompt_cache_breakpoint": CACHE_BREAKPOINT}
        content.append(cast(ResponseInputTextParam, {**head, **head_extra}))
        question = question[len(cached_prefix) :]
    content.append(ResponseInputTextParam(type="input_text", text=question))
    for photo in photos:
        encoded = base64.b64encode(photo).decode("ascii")
        content.append(
            ResponseInputImageParam(
                type="input_image",
                image_url=f"data:image/jpeg;base64,{encoded}",
                detail=IMAGE_DETAIL,
            )
        )
    return content


def _usage(raw_usage: Any) -> dict[str, int]:
    """Расход ответа. `cached` и `reasoning` — для замера (#1267), в `model_usage` не пишутся."""
    if raw_usage is None:
        return {}
    usage = {"input": raw_usage.input_tokens, "output": raw_usage.output_tokens}
    cached = getattr(getattr(raw_usage, "input_tokens_details", None), "cached_tokens", None)
    reasoning = getattr(getattr(raw_usage, "output_tokens_details", None), "reasoning_tokens", None)
    if isinstance(cached, int):
        usage["cached"] = cached
    if isinstance(reasoning, int):
        usage["reasoning"] = reasoning
    # Поле SDK 2.9 не описано — приходит как лишнее поле ответа.
    written = getattr(getattr(raw_usage, "input_tokens_details", None), "cache_write_tokens", None)
    if isinstance(written, int):
        usage["cache_write"] = written
    return usage


def _note(
    kind: str,
    model: str,
    usage: dict[str, int],
    *,
    ok: bool,
    key_owner: str = "hq",
    provider: str = "openai",
) -> None:
    """Учесть вызов (D537). Сбой учёта в журнал процесса, ответ человеку он не меняет."""
    from .failover import CONNECTION

    call = build_call(
        kind,
        model,
        ok=ok,
        input_tokens=usage.get("input"),
        output_tokens=usage.get("output"),
        key_owner=key_owner,
        provider=provider,
        connection_id=CONNECTION.get(),
    )
    model_usage.record(call)
    note_call(call)


def _ask_model_once(
    *,
    kind: str,
    instructions: str,
    question: str,
    schema: dict[str, Any],
    photo: bytes | None,
    settings: RecognizeSettings,
    model: str | None = None,
    photos: Sequence[bytes] = (),
    cached_prefix: str = "",
) -> ModelAnswer:
    """Спросить модель со строгой схемой ответа. Кадр уходит тем же запросом.

    `photos` — кадры пачки с комментарием (D208): уходят все, тем же запросом и
    в порядке съёмки. `photo` — одиночный кадр, как было; вместе их не передают.

    `model` перекрывает имя из настроек — это нужно замеру точности (T035),
    который гоняет один и тот же запрос по нескольким моделям. В работе бота
    имя берётся из конфига и никогда из кода.

    `cached_prefix` — начало `question`, неизменное от запроса к запросу: за ним ставится
    явная точка кэша провайдера, чтобы кэшировалось и оно, а не только инструкции (#1267).
    Только на модели из настроек: у остальных (замер гоняет и старые) параметра может не быть.

    `kind` — вид вызова для учёта расхода (D537, коды — `domain.model_usage`): обязателен,
    чтобы новое место вызова не могло про учёт забыть. Каждый ушедший к провайдеру запрос
    пишется строкой в `model_usage` — и удавшийся, и отказанный.

    Перед запросом — месячный потолок расхода пространства (D759): достигнут — вызова нет,
    `ModelLimitReached` (вид `ModelUnavailable`: дверь уходит на ручной выбор).
    """
    authorize(settings)
    from .providers import PROVIDERS

    provider = PROVIDERS.get(settings.provider)
    if provider is None:
        raise SpaceModelUnavailable("Unknown space provider")
    if (photo is not None or photos) and not provider.vision:
        raise SpaceModelUnavailable(
            "Photo analysis unavailable; enter text. / Анализ фото недоступен; введите текст."
        )
    ensure_within_cap(key_owner=settings.key_owner)
    if settings.provider in {"anthropic", "deepseek"}:
        if settings.provider == "anthropic":
            from .anthropic_client import ask
        else:
            from .deepseek_client import ask

        used_model = (
            os.environ.get("ANTHROPIC_MODEL", provider.model)
            if settings.provider == "anthropic"
            else provider.model
        )
        try:
            payload, usage = ask(
                settings.api_key,
                used_model,
                instructions,
                question,
                schema,
                (photo,) if photo is not None else tuple(photos),
                settings.timeout,
            )
        except (ModelUnavailable, ModelKeyRejected) as exc:
            if settings.connection_id:
                _note(
                    kind,
                    used_model,
                    {},
                    ok=False,
                    key_owner=settings.key_owner,
                    provider=settings.provider,
                )
                raise
            state = "rejected" if isinstance(exc, ModelKeyRejected) else "unavailable"
            model_key.note_failure(model_tenant(), settings.api_key, state)
            _note(
                kind,
                used_model,
                {},
                ok=False,
                key_owner=settings.key_owner,
                provider=settings.provider,
            )
            raise SpaceModelUnavailable(
                "Space provider unavailable; check its key and balance"
            ) from None
        _note(
            kind,
            used_model,
            usage,
            ok=True,
            key_owner=settings.key_owner,
            provider=settings.provider,
        )
        return ModelAnswer(payload=payload, usage=usage)
    client = _new_client(settings)
    text_format = ResponseFormatTextJSONSchemaConfigParam(
        type="json_schema",
        name=SCHEMA_NAME,
        schema=schema,
        strict=True,
    )
    text_config: ResponseTextConfigParam = {"format": text_format}
    message: EasyInputMessageParam = {
        "role": "user",
        "content": [],
    }
    used_model = model or settings.model
    cache_prefix = cached_prefix if used_model == settings.model else ""
    message["content"] = _content(
        question, (photo,) if photo is not None else tuple(photos), cache_prefix
    )
    # Глубина рассуждения (#1267) — только у разбора и только на модели из настроек:
    # сведение, перевод и правка идут на своих (дешёвых) моделях и свои запросы не меняют.
    # Значение проверено в `config`; `Reasoning.effort` в SDK — узкий Literal, а провайдер
    # принимает больше (none, xhigh, max), поэтому словарём.
    extra: dict[str, Any] = (
        {"reasoning": {"effort": settings.reasoning_effort}}
        if settings.reasoning_effort and kind == KIND_RECOGNIZE and used_model == settings.model
        else {}
    )
    if cache_prefix:
        extra["extra_body"] = {"prompt_cache_options": CACHE_OPTIONS}
    try:
        with measure("model"):
            response = client.responses.create(
                model=used_model,
                instructions=instructions,
                input=[message],
                text=text_config,
                **extra,
                # Кадры кухни (на них бывают лица) и записи не оставляем у OpenAI:
                # без `store=False` Responses хранит запрос и ответ у себя. Цепочек
                # ответов (`previous_response_id`) у нас нет, хранить незачем.
                store=False,
                max_output_tokens=MAX_OUTPUT_TOKENS,
            )
    except OpenAIError as exc:
        _note(kind, used_model, {}, ok=False, key_owner=settings.key_owner)
        if settings.connection_id:
            error = ModelUnavailable("Provider request failed")
            error.status_code = getattr(exc, "status_code", None)
            error.code = getattr(exc, "code", None)
            error.retry_connection = (
                error.status_code is None
                or error.status_code in {401, 402, 403, 429}
                or error.status_code >= 500
            )
            raise error from None
        if settings.key_owner == "space":
            state = "rejected" if getattr(exc, "status_code", None) in {401, 403} else "unavailable"
            model_key.note_failure(model_tenant(), settings.api_key, state)
            raise SpaceModelUnavailable(
                "Ключ пространства отклонён или недоступен. Проверьте ключ и баланс OpenAI "
                "у администратора пространства. / The space key is rejected or unavailable. "
                "Ask your space administrator to check the key and OpenAI balance."
            ) from None
        raise ModelUnavailable(f"Модель не ответила ({safe_provider_error(exc)})") from None
    raw_usage = response.usage
    usage = _usage(raw_usage)
    if getattr(response, "status", None) == "incomplete":
        _note(kind, used_model, usage, ok=False, key_owner=settings.key_owner)
        raise ModelUnavailable(
            f"Ответ модели обрезан потолком в {MAX_OUTPUT_TOKENS} токенов — разбор не принят"
        )

    raw = response.output_text
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        _note(kind, used_model, usage, ok=False, key_owner=settings.key_owner)
        raise ModelUnavailable(
            f"Ответ модели не разобран как JSON, хотя запрошена строгая схема: {exc}"
        ) from None
    if not isinstance(payload, dict):
        _note(kind, used_model, usage, ok=False, key_owner=settings.key_owner)
        raise ModelUnavailable("Ответ модели — не объект, хотя запрошена строгая схема")

    _note(kind, used_model, usage, ok=True, key_owner=settings.key_owner)
    return ModelAnswer(payload=payload, usage=usage)


def ask_model(
    *,
    kind: str,
    instructions: str,
    question: str,
    schema: dict[str, Any],
    photo: bytes | None,
    settings: RecognizeSettings,
    model: str | None = None,
    photos: Sequence[bytes] = (),
    cached_prefix: str = "",
) -> ModelAnswer:
    """Typed buffered inference boundary; provider failover never replays domain writes."""
    from .failover import run

    return cast(
        ModelAnswer,
        run(
            _ask_model_once,
            settings,
            {
                "kind": kind,
                "instructions": instructions,
                "question": question,
                "schema": schema,
                "photo": photo,
                "model": model,
                "photos": photos,
                "cached_prefix": cached_prefix,
            },
        ),
    )
