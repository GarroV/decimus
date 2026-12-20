"""The selected synthetic webinar report is bilingual without paid model calls."""

from dataclasses import replace

from test_web_app import карточка, шапка

from src.db import document_cache, queries
from src.db.reach import Reach
from src.report import localized
from tools.seed_open_demo import _prepare_report_translation


def test_seeded_webinar_translation_is_used_without_model(monkeypatch):
    detail = карточка(replace(шапка(), report_lang="en", speech_lang="en"))
    detail = replace(
        detail,
        findings=(
            replace(
                detail.findings[0],
                lang="en",
                text="Footprints by the entrance after the rain.",
                comment=None,
            ),
        ),
        info=(),
    )
    saved = {}
    monkeypatch.setattr(queries, "get_inspection", lambda *a, **kw: detail)
    monkeypatch.setattr(document_cache, "save", lambda ident, **kw: saved.update(kw))
    _prepare_report_translation(str(detail.inspection.id), detail.inspection.tenant_code)
    assert saved["payload"]["memo"][detail.findings[0].text] == "Следы обуви у входа после дождя."
    monkeypatch.setattr(
        document_cache,
        "load",
        lambda ident, **kw: (
            {"memo": saved["payload"]["memo"]}
            if kw["fingerprint"] == saved["fingerprint"]
            else None
        ),
    )
    monkeypatch.setattr(
        localized,
        "translate_texts",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("paid model call")),
    )
    output = localized.detail_in(
        detail, lang="ru", reach=Reach(detail.inspection.tenant_code, None, None)
    )
    assert output.findings[0].text == "Следы обуви у входа после дождя."
    assert detail.findings[0].text == "Footprints by the entrance after the rain."
