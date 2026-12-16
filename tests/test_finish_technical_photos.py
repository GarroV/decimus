"""The real completion entry point must preload checkpoint-only photo evidence."""

# ruff: noqa: F811 — shared fixture
import io
import json

import pytest
from bot_harness import CHAT_ID, make_bot, text_message
from PIL import Image
from test_technical_checks import technical_env  # noqa: F401

from src.bot.routers import finish
from src.domain import start_inspection
from src.domain.config import check_environment
from src.domain.technical import confirm, register_photo
from src.domain.uploads import save_upload


@pytest.mark.asyncio
async def test_finish_preloads_photo_attached_only_to_required_checkpoint(
    technical_env, monkeypatch
):
    manifest = technical_env / "technical_checks.json"
    data = json.loads(manifest.read_text())
    data["checks"] = [dict(data["checks"][0], kind="info", requires_photo=True)]
    manifest.write_text(json.dumps(data))
    run = start_inspection(CHAT_ID, "Sample-1", "planned", "en")
    stream = io.BytesIO()
    Image.new("RGB", (20, 20), "green").save(stream, "JPEG")
    ref = save_upload(stream.getvalue(), check_environment(), owner=CHAT_ID)
    register_photo(CHAT_ID, run.run_id, ref)
    confirm(
        CHAT_ID,
        run_id=run.run_id,
        check_id="TC001",
        zone="hot_kitchen",
        status="recorded",
        photos=[ref],
    )

    class ReachedPdf(BaseException):
        pass

    original_build = finish.build_pdf

    def build(*args, **kwargs):
        pdf = original_build(*args, **kwargs)
        assert pdf.read_bytes().startswith(b"%PDF-")
        raise ReachedPdf()

    monkeypatch.setattr(finish, "build_pdf", build)
    monkeypatch.setattr(finish, "inspection_country", lambda _: None)
    monkeypatch.setattr(finish, "translate_comments", lambda *args, **kwargs: 0)
    bot, _session = make_bot()
    with pytest.raises(ReachedPdf):
        await finish.deliver(text_message("finish").as_(bot), CHAT_ID, "en", allow_missing=False)
