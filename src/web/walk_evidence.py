"""Current-visit photo choices; historical evidence never enters the picker."""

from typing import Any

from src.domain.models import Inspection
from src.domain.uploads import is_upload_ref


def current_photos(inspection: Inspection) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    seen: set[str] = set()

    def add(refs: Any, source: str, code: str, zone: str, text: str = "") -> None:
        for ref in refs:
            if isinstance(ref, str) and is_upload_ref(ref) and ref not in seen:
                seen.add(ref)
                result.append(dict(ref=ref, source=source, code=code, zone=zone, text=text))

    for finding in inspection.findings:
        add(finding.photos, "finding", finding.code, finding.zone, finding.text)
    for code, answer in inspection.info.items():
        add(answer.photos, "info", code, "")
    for key, answer in inspection.technical_checks.items():
        add(answer.get("photos", []), "technical", key.split(":", 1)[0], answer.get("zone", ""))
    return result
