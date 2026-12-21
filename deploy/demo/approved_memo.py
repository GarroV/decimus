"""Run only inside decimus-demo-web; preview is read-only, apply needs night signal."""

import json
import os
import sys

from src.db import document_cache, queries
from src.db.pool import connection
from src.db.reach import Reach
from src.db.space import acting_space
from src.report.localized import fingerprint, memo_fingerprint

MEMO = {
    "Footprints by the entrance after the rain.": "Следы обуви у входа после дождя.",
    "Test order: no remarks.": "Пробный заказ: замечаний нет.",
}


def prepare(apply=False, reset=False):
    if not (
        (os.environ.get("WEB_DEMO") == "1")
        or (
            reset
            and os.environ.get("SEED_WEB_DEMO_FORCE") == "1"
            and os.environ.get("DEMO_PHOTOS_DIR") == "/photos"
        )
    ):
        raise RuntimeError("Wrong demo target")
    with acting_space("HQ"), connection(os.environ["DATABASE_URL"]) as c:
        c.execute("set transaction read only")
        rows = c.execute(
            "select i.id::text from inspections i join units u on u.id=i.unit_id "
            "where u.name='Hillcrest-1' and i.tenant_code='HQ' and i.status='finalized' "
            "and i.origin<>'legacy' and i.retracted_at is null order by i.inspection_date desc"
        ).fetchall()
    selected = []
    for (ident,) in rows:
        with acting_space("HQ"):
            d = queries.get_inspection(ident, reach=Reach("HQ", None, None), include_on_review=True)
        words = [v for f in d.findings for v in (f.text, f.comment)] + [x.text for x in d.info]
        if set(x for x in words if x) == set(MEMO):
            selected.append((ident, d, words))
    if len(selected) != 1:
        raise RuntimeError("Expected exactly one synthetic matching report, refusing broad update")
    ident, d, words = selected[0]
    fp = memo_fingerprint(words)
    with acting_space("HQ"), connection(os.environ["DATABASE_URL"]) as c:
        c.execute("set transaction read only")
        cache = c.execute(
            "select lang,kind,fingerprint,payload,created_at::text from inspection_document_cache "
            "where inspection_id=%s and kind='translation' and lang in ('ru','en')",
            (ident,),
        ).fetchall()
    before = {
        "inspection_id": ident,
        "detail_fingerprint": fingerprint(d),
        "memo_fingerprint": fp,
        "cache_rows": cache,
        "scope": "Only this synthetic HQ/Hillcrest-1 report; no inspection/photo/state changes",
    }
    if apply:
        for lang, _kind, key, payload, _created in cache:
            if lang == "ru" and key == fp:
                if payload != {"memo": MEMO}:
                    raise RuntimeError("Existing memo differs; refusing overwrite")
        with acting_space("HQ"):
            document_cache.save(
                ident,
                lang="ru",
                kind="translation",
                fingerprint=fp,
                payload={"memo": MEMO},
                reach=Reach("HQ", None, None),
            )
    print(json.dumps(before, ensure_ascii=False, default=str))
    return before


if __name__ == "__main__":
    apply = "--apply" in sys.argv
    if apply:
        from datetime import datetime
        from zoneinfo import ZoneInfo

        if not (
            datetime.now(ZoneInfo("Europe/Belgrade")).hour >= 23 or "--existing-reset" in sys.argv
        ):
            raise RuntimeError("Night-only targeted apply")
    prepare(apply)
