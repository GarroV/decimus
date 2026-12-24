"""Каталог инструментов загрузки проверок задним числом (D305–D310, D332–D335): описания для агента.

Отдельным файлом от `catalogue.py` только по размеру: тот и так перерос
предел. Здесь — данные, а не логика: имя, текст для агента, схема аргументов
и обработчик из `src.mcp.imports`. Вид (`KIND_IMPORT`) и запись в общий
каталог ставит `catalogue.py` — одним местом, чтобы инструмент этого файла не
мог оказаться в каталоге с чужим видом и, значит, мимо права
`MCP_IMPORT_TENANTS`.

Текст описаний — для LLM-агента, который ведёт коллегу по загрузке: что
передать, что проверить до вызова и что показать человеку после. Главное в нём
— два режима (D334): агент обязан однозначно понять, когда `history` (старый
отчёт, оценку переносить как есть и НЕ подгонять), а когда `current`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from . import (
    import_batch,
    import_info,
    import_match,
    import_photo_link,
    import_photos,
    import_suggest,
    imports,
)

_ID: dict[str, object] = {
    "type": "string",
    "description": (
        "Identifier (UUID) of the imported draft, as returned by "
        "import_create_inspection or import_list_drafts."
    ),
}

_N: dict[str, object] = {
    "type": "integer",
    "description": "Number n of the finding inside this draft, as shown in its findings list.",
}

_CONFIRM_UNIT: dict[str, object] = {
    "type": "string",
    "description": (
        "Unit (pizzeria) name exactly as recorded on the draft. Confirmation, not a "
        "filter: read it from import_get_inspection and confirm with the person; on "
        "mismatch nothing happens and the answer says what the draft actually is."
    ),
}

_CONFIRM_DATE: dict[str, object] = {
    "type": "string",
    "description": (
        "Inspection date exactly as recorded on the draft, YYYY-MM-DD. Confirmation, "
        "not a filter: on mismatch nothing happens."
    ),
}

#: Общее вступление: два режима. Повторяется в описании создания черновика —
#: агент читает описания по одному, и выбор режима обязан быть виден там, где
#: он делается.
_MODES = (
    "TWO MODES — chosen when the draft is created and never changed:\n"
    "• mode=history — an OLD report made under the PREVIOUS methodology (Qvalon PDF "
    "with 'Score 95.29, Status, Issues', old checklists of 253/217/150 questions, "
    "Bitrix, spreadsheets, free text). The score is transferred EXACTLY as printed in "
    "the report and is never recomputed: do NOT adjust findings to make any number "
    "match, do NOT convert the old score to the current scale. Findings are a "
    "description of the report: wording is required; item code, class (D1/D2/D3) and "
    "zone only if the report states them.\n"
    "• mode=current — a RECENT inspection made under TODAY's checklist (e.g. two weeks "
    "ago), entered after the fact. Only the current version of the reference checklist "
    "is allowed; the engine checks every finding and computes the score exactly as for "
    "a live audit.\n"
    "If unsure which mode applies — ask the person; never guess."
)

_CODE = (
    "Checklist item code (e.g. CLN05), never its wording. current: required, must exist "
    "in the current checklist version (checklist_items). history: optional — give it "
    "only if the old report names the item; an unknown code is kept and returned as a "
    "warning, not refused. Pass an empty string on edit to clear it."
)
_LEVEL = (
    "current: required — D1, D2 or D3 for a violation (must be allowed for this item), "
    "D0 for an informational record, or R for a recommendation (code NOTE for a general "
    "note); decide by the item's criteria, never by feel. history: optional — D1, D2 or "
    "D3 only if the old report states the class; omitted means 'no class' (old "
    "checklists had none). Pass an empty string on edit to clear it."
)
_ZONE = (
    "Zone code (e.g. hot_kitchen) — the PLACE where it was seen, as the report says. "
    "current: required, from the version's zone directory; outside the item's usual "
    "list it is accepted and flagged zone_unusual. history: optional — only if the "
    "report names the place. Pass an empty string on edit to clear it."
)
_TEXT = (
    "Finding wording exactly as the report states the fact, in the draft's text "
    "language. Only the fact: no scale beyond what the report says, no guessed "
    "damage, no remarks to the person. Max 1000 characters. Required in both modes."
)
_COMMENT = "Optional recommendation inside the finding, as in the original report."
_REPEAT = (
    "True if the report marks this finding as a REPEAT of the previous inspection. "
    "Only when the report says so. current: its deduction is doubled. history: stored "
    "as a mark only, the score does not change."
)


@dataclass(frozen=True)
class ImportTool:
    """Одна запись каталога загрузки — без вида: его ставит `catalogue.py`."""

    name: str
    description: str
    input_schema: dict[str, object]
    handler: Callable[..., dict[str, object]]


def _schema(properties: dict[str, object], required: list[str]) -> dict[str, object]:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


IMPORT_TOOLS: tuple[ImportTool, ...] = (
    ImportTool(
        name="create_unit",
        description=(
            "Add a NEW unit (pizzeria) to the unit directory — for when "
            "import_create_inspection says the unit does not exist. Ask the person to "
            "confirm before calling. The name follows the network rule: 'City-N' in "
            "English (e.g. 'Belgrade-3'); a city of another country is refused. An "
            "unfamiliar city is refused until the person confirms it — then repeat the "
            "call with confirm_new_city=true. A unit that already exists is refused and "
            "named. Returns the canonical unit name and country: use exactly that name "
            "as unit afterwards."
        ),
        input_schema=_schema(
            {
                "country": {
                    "type": "string",
                    "description": "Country code of the network, e.g. RS, SI, ME.",
                },
                "name": {
                    "type": "string",
                    "description": "Unit name as the person wrote it, e.g. 'Belgrade 3'.",
                },
                "confirm_new_city": {
                    "type": "boolean",
                    "description": "true only after the person confirmed that the city is "
                    "new to the network. Default false.",
                },
            },
            ["country", "name"],
        ),
        handler=imports.create_unit,
    ),
    ImportTool(
        name="import_create_inspection",
        description=(
            "Start entering ONE inspection after the fact: creates a DRAFT with no "
            "findings. Accepted drafts appear in the unit's history and analytics next to "
            "live audits.\n\n" + _MODES + "\n\n"
            "mode=history requires unit, date and reported_pct (the score printed in the "
            "old report, e.g. 'Score 95.29' → 95.29 — it BECOMES the inspection's score). "
            "Optional: reported_grade (only if the report prints a letter), "
            "reported_status (the report's status words as printed: 'Passed', "
            "'Not passed', 'Issues (D2)', 'Critical (D3)'…), legacy_method (which old "
            "methodology: 'Qvalon 133', 'old checklist 253'…), auditor, source_ref. Do not "
            "pass checklist_code/checklist_version in this mode.\n"
            "history WITHOUT a score: when the old report has a visit but no percentage at "
            "all (only remarks text, a table of ticks with no total, an empty dated row, "
            "a letter with no score) pass no_score=true + no_score_reason (short: why "
            "there is no score) + source_ref (link to the source page) and NO "
            "reported_pct/reported_grade. The visit is stored as a fact: unit, date, "
            "reason, source. It has no score or letter, stays out of averages, ratings, "
            "trends and partner letters, and counts only as a visit. Without no_score a "
            "missing reported_pct is still a refusal — never pass it to 'skip' a score "
            "that exists. Findings are optional (remark text may be added as findings "
            "without a class).\n"
            "mode=current requires unit, date and auditor (the name is taken from the "
            "signed-in person's card in People when it has one; auditor is then only "
            "the fallback). The draft is bound to the "
            "current version of the reference checklist automatically; naming another "
            "checklist or an older version is refused. reported_pct/reported_grade are "
            "optional and used only to compare with the engine's score.\n\n"
            "The unit must already exist in the unit directory. If it does not, tell the "
            "person and offer to create it with create_unit (only with their "
            "confirmation), then continue here. Next: add each finding with "
            "import_add_finding, review with import_get_inspection, then "
            "import_accept_inspection."
        ),
        input_schema=_schema(
            {
                "mode": {
                    "type": "string",
                    "enum": ["history", "current"],
                    "description": "history — old report under the previous methodology, "
                    "score as printed, never recomputed; current — recent inspection "
                    "under today's checklist, scored by the engine. Fixed for the draft.",
                },
                "unit": {
                    "type": "string",
                    "description": "Unit (pizzeria) name as in the unit directory.",
                },
                "date": {
                    "type": "string",
                    "description": "Date of the visit from the report, YYYY-MM-DD. "
                    "Not in the future.",
                },
                "reported_pct": {
                    "type": "number",
                    "description": "Score printed in the report, 0–100. history: REQUIRED "
                    "(unless no_score=true) and it is the inspection's score as is. current: "
                    "optional, only compared with the engine's score.",
                },
                "reported_grade": {
                    "type": "string",
                    "description": "Grade letter printed in the report, if any. history: "
                    "kept as the inspection's letter (omit when the report has none). "
                    "current: comparison only.",
                },
                "reported_status": {
                    "type": "string",
                    "description": "history only: the old report's status words as "
                    "printed (e.g. Passed, Not passed, Good, Issues (D2), Critical (D3)). "
                    "Max 60 characters.",
                },
                "legacy_method": {
                    "type": "string",
                    "description": "history only: label of the old methodology the "
                    "inspection was made by (e.g. 'Qvalon 133', 'old checklist 253'). "
                    "Max 100 characters.",
                },
                "auditor": {
                    "type": "string",
                    "description": "Auditor name as printed in the report. Required in "
                    "current, optional in history.",
                },
                "checklist_code": {
                    "type": "string",
                    "description": "current only, optional: the reference checklist code "
                    "(anything else is refused). Do not pass in history.",
                },
                "checklist_version": {
                    "type": "string",
                    "description": "current only, optional: must equal the current "
                    "version (checklist_versions); an older one is refused. Do not pass "
                    "in history.",
                },
                "kind": {
                    "type": "string",
                    "description": "planned (default), repeat or unscheduled.",
                },
                "report_lang": {
                    "type": "string",
                    "description": "Language of the report: ru (default) or en.",
                },
                "text_lang": {
                    "type": "string",
                    "description": "Language the finding wordings are written in, two "
                    "letters (default: report_lang).",
                },
                "source_ref": {
                    "type": "string",
                    "description": "Link or name of the original document (Bitrix link, "
                    "file name), so the import can be traced back.",
                },
                "second_visit": {
                    "type": "boolean",
                    "description": "Only when the person confirms this is a second visit "
                    "to the same pizzeria on the same day. Without it an existing "
                    "inspection of that pizzeria and date is a refusal: the same report "
                    "must not be imported twice.",
                },
                "no_score": {
                    "type": "boolean",
                    "description": "history only: the report has no score at all but the "
                    "visit happened (D794). Requires no_score_reason and source_ref; "
                    "reported_pct and reported_grade must be omitted.",
                },
                "no_score_reason": {
                    "type": "string",
                    "description": "history, with no_score=true: short reason there is "
                    "no score ('remarks text only', 'ticks table without a total', 'empty "
                    "row with a date'). Max 300 characters.",
                },
            },
            ["mode", "unit", "date"],
        ),
        handler=imports.import_create_inspection,
    ),
    ImportTool(
        name="import_add_finding",
        description=(
            "Add one finding from the report to an imported draft. Behaviour depends on "
            "the draft's mode (see import_get_inspection → mode).\n"
            "current: code, level, zone and text are required; the engine checks the "
            "finding against the current checklist version exactly as for a live audit "
            "(item exists, class allowed, zone exists, one item + zone pair is one "
            "finding; D0 and R do not occupy the pair) and recomputes the score. On "
            "refusal nothing is written and the engine's reason is returned.\n"
            "history: text is required; code, level (D1/D2/D3) and zone only if the old "
            "report states them — omitted ones are stored as 'not given' ('no class' for "
            "level). The score does NOT change: it stays as in the old report. Unknown "
            "codes/zones come back as warnings — show them to the person.\n\n"
            "One call per finding, as the person confirms it. Never invent findings, "
            "codes, classes or zones the report does not state — find the item with "
            "import_match_findings first, then ask the person instead of guessing.\n"
            "The answer is short: the added finding, score (pct, grade), counts, warnings "
            "and findings_total. The full list, deductions and per-zone breakdown are in "
            "import_get_inspection."
        ),
        input_schema=_schema(
            {
                "inspection_id": _ID,
                "code": {"type": "string", "description": _CODE},
                "level": {"type": "string", "description": _LEVEL},
                "zone": {"type": "string", "description": _ZONE},
                "text": {"type": "string", "description": _TEXT},
                "comment": {"type": "string", "description": _COMMENT},
                "repeat": {"type": "boolean", "description": _REPEAT},
            },
            ["inspection_id", "text"],
        ),
        handler=imports.import_add_finding,
    ),
    ImportTool(
        name="import_match_findings",
        description=(
            "Read-only: for ALL dictated findings at once (up to 50), pick the checklist "
            "item, class and zone with the SAME pipeline as the Telegram bot: place words "
            "-> fast path for unambiguous phrases -> the model over the FULL item list of "
            "the draft's checklist edition -> the class decided by the item's full criteria "
            "(one met condition of a class is enough). Call it ONCE after the dictation, "
            "instead of browsing checklist_items.\n"
            "Input: inspection_id, findings = [{text, zone?}] (text = the finding's wording "
            "as dictated; zone = a place code, only if the person named it).\n"
            "Answer: results[] in the input order, each with n, text and either "
            "code, level (D1/D2/D3), zone, item_label (e.g. 'Cleanliness 13'), item_title "
            "(the item's wording in the report language) — ready for import_add_findings; "
            "or no_item=true with a reason (nothing in this checklist fits: do not invent "
            "an item, ask the person); optional need_fact (ONE short question: a fact the "
            "class criteria need, or the place if it is unknown — ask it in the person's "
            "language) and doubt (the pick is uncertain: check it, e.g. with "
            "checklist_item). The model was unavailable -> fallback='word_map' on the "
            "answer and on the affected results: those carry only word-map candidates "
            "without a class — show the options, never pick silently.\n"
            "Show the person item_label/item_title and the class in words, never codes."
        ),
        input_schema=_schema(
            {
                "inspection_id": _ID,
                "findings": {
                    "type": "array",
                    "description": "Up to 50 dictated findings.",
                    "maxItems": 50,
                    "items": {
                        "type": "object",
                        "properties": {
                            "text": {
                                "type": "string",
                                "description": "The finding's wording or what was seen/said. "
                                "Max 1000 characters.",
                            },
                            "zone": {
                                "type": "string",
                                "description": "Optional zone code (e.g. hot_kitchen) where it "
                                "was seen; omit unless the person named the place.",
                            },
                        },
                        "required": ["text"],
                        "additionalProperties": False,
                    },
                },
            },
            ["inspection_id", "findings"],
        ),
        handler=import_match.import_match_findings,
    ),
    ImportTool(
        name="import_suggest_items",
        description=(
            "Read-only: pick the checklist item, class and zone for ONE finding — the same "
            "pipeline as import_match_findings and the bot (prefer import_match_findings "
            "for a whole dictation). Input: inspection_id, text, optional zone (place code).\n"
            "Answer: candidates = ONE candidate (code, item_label, item_title, levels, "
            "level, zone, optional need_fact / doubt), single (true when there is nothing "
            "to ask or doubt: put it in the summary without a question); or no_item=true "
            "with a reason; or, when the model was unavailable, fallback='word_map' with "
            "up to 5 word-map candidates without a class (show 1-3 options, never pick "
            "silently). In mode=history item codes are optional — use this only if the old "
            "report names the item or the person wants to link one."
        ),
        input_schema=_schema(
            {
                "inspection_id": _ID,
                "text": {
                    "type": "string",
                    "description": "The finding's wording or what was seen/said. Max 1000 "
                    "characters.",
                },
                "zone": {
                    "type": "string",
                    "description": "Optional zone code (e.g. hot_kitchen) where it was seen.",
                },
            },
            ["inspection_id", "text"],
        ),
        handler=import_suggest.import_suggest_items,
    ),
    ImportTool(
        name="import_add_findings",
        description=(
            "Add SEVERAL findings to an imported draft in one call (up to 50). Use it only "
            "for findings the person has ALREADY confirmed; each one goes through exactly "
            "the same check as import_add_finding (current: the engine checks code, class, "
            "zone and recomputes the score; history: as in the old report).\n"
            "NOT atomic: the findings that passed are written and stay; each refused one "
            "comes back in refused with its index in your list and the reason — fix those "
            "and send them again, do not resend the written ones. The answer is short: "
            "added (index, n), refused, score (pct, grade), counts, warnings, "
            "findings_total; the full view is import_get_inspection."
        ),
        input_schema=_schema(
            {
                "inspection_id": _ID,
                "findings": {
                    "type": "array",
                    "maxItems": import_batch.MAX_BATCH,
                    "description": "Confirmed findings, in order. Each is an object with "
                    "the same fields as import_add_finding: text (required), code, level, "
                    "zone, comment, repeat.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string", "description": _TEXT},
                            "code": {"type": "string", "description": _CODE},
                            "level": {"type": "string", "description": _LEVEL},
                            "zone": {"type": "string", "description": _ZONE},
                            "comment": {"type": "string", "description": _COMMENT},
                            "repeat": {"type": "boolean", "description": _REPEAT},
                        },
                        "required": ["text"],
                        "additionalProperties": False,
                    },
                },
            },
            ["inspection_id", "findings"],
        ),
        handler=import_batch.import_add_findings,
    ),
    ImportTool(
        name="import_edit_finding",
        description=(
            "Correct one finding of an imported draft by its number n. Only the given "
            "fields change. current: the engine re-checks the finding against the "
            "current checklist version and recomputes the score; a recommendation (R) and "
            "a violation cannot be turned into each other by editing — remove and add "
            "again. history: nothing is recomputed; pass an empty string for code, level "
            "or zone to mark it 'not given'. Pass comment as an empty string to clear it. "
            "The answer is short (the edited finding, score, counts, warnings); the full "
            "view is import_get_inspection."
        ),
        input_schema=_schema(
            {
                "inspection_id": _ID,
                "n": _N,
                "code": {"type": "string", "description": _CODE},
                "level": {"type": "string", "description": _LEVEL},
                "zone": {"type": "string", "description": _ZONE},
                "text": {"type": "string", "description": _TEXT},
                "comment": {"type": "string", "description": _COMMENT},
                "repeat": {"type": "boolean", "description": _REPEAT},
            },
            ["inspection_id", "n"],
        ),
        handler=imports.import_edit_finding,
    ),
    ImportTool(
        name="import_edit_inspection",
        description=(
            "Correct the HEADER of an imported DRAFT before it is accepted: the "
            "inspection date, the unit (pizzeria), the auditor, the kind. Only the given "
            "fields change; the score and the findings stay as they are (date and unit "
            "do not affect them). The date must not be in the future; the unit is "
            "resolved by the directory, as at creation; one inspection per unit and day "
            "unless second_visit=true. An ACCEPTED inspection is not edited here — use "
            "move_inspection (date/unit with a recorded reason). The answer is short."
        ),
        input_schema=_schema(
            {
                "inspection_id": _ID,
                "date": {"type": "string", "description": "New inspection date, YYYY-MM-DD."},
                "unit": {"type": "string", "description": "New unit (pizzeria) name."},
                "auditor": {"type": "string", "description": "New auditor name."},
                "kind": {"type": "string", "description": "New inspection kind."},
                "second_visit": {
                    "type": "boolean",
                    "description": "True only if the person confirmed a second visit that day.",
                },
            },
            ["inspection_id"],
        ),
        handler=imports.import_edit_inspection,
    ),
    ImportTool(
        name="import_remove_finding",
        description=(
            "Remove one finding (with its photos) from an imported draft by its number "
            "n. current: the score is recomputed by the engine. history: the score stays "
            "as in the old report. The answer is short (score, counts, findings_total); "
            "the full view is import_get_inspection."
        ),
        input_schema=_schema({"inspection_id": _ID, "n": _N}, ["inspection_id", "n"]),
        handler=imports.import_remove_finding,
    ),
    ImportTool(
        name="import_get_inspection",
        description=(
            "Read an imported inspection (draft or accepted): its mode, header and "
            "findings with their numbers.\n"
            "mode=history: the score (pct, grade) is the old report's, as is, with the "
            "report's status and the old methodology label; there are no deductions or "
            "per-zone breakdown and nothing to compare — check with the person that pct, "
            "letter and status match the report exactly. A visit without a score has "
            "pct and grade null, no_score true and its no_score_reason and source_ref.\n"
            "mode=current: the engine's score (pct, grade, deductions, per-zone "
            "breakdown) and, if the report's score was given, the comparison "
            "(matches_reported, pct_diff). A difference usually means a missing, extra or "
            "mis-levelled finding or a missed repeat mark — show it to the person before "
            "accepting."
        ),
        input_schema=_schema({"inspection_id": _ID}, ["inspection_id"]),
        handler=imports.import_get_inspection,
    ),
    ImportTool(
        name="import_list_drafts",
        description=(
            "List this space's imported drafts that are not accepted yet: mode "
            "(history/current), unit, date, checklist version (legacy:<label> for "
            "history), score and reported score, number of findings."
        ),
        input_schema=_schema({}, []),
        handler=imports.import_list_drafts,
    ),
    ImportTool(
        name="import_add_photo",
        description=(
            "Attach a photo from the old report to one finding of an imported draft. "
            "Optional: a finding without a photo is fine for imports. Last resort only: "
            "for photos the person sent or keeps in a folder use local_attach_photos or "
            "import_upload_photos — they carry the original, while base64 typed into "
            "this argument ends up as a thumbnail whose labels and dates are unreadable "
            "in the PDF (the answer warns with low_resolution). The image is passed as "
            "base64 (JPEG, PNG, WebP or HEIC/HEIF; source up to 6 MB, 25 megapixels). "
            "The server detects the file signature, applies EXIF rotation and compresses "
            "it to JPEG up to 700 KB. Only inline-photo requests may exceed 1 MB. "
            "The same image is not attached twice to one finding."
        ),
        input_schema=_schema(
            {
                "inspection_id": _ID,
                "n": _N,
                "image_base64": {
                    "type": "string",
                    "description": "Image bytes, base64-encoded (no data: prefix).",
                },
                "mime": {
                    "type": "string",
                    "description": (
                        "Original MIME hint; the server verifies the actual image signature."
                    ),
                },
            },
            ["inspection_id", "n", "image_base64", "mime"],
        ),
        handler=imports.import_add_photo,
    ),
    ImportTool(
        name="import_upload_photos",
        description=(
            "Upload the photos attached to the chat to ONE imported draft. Photos "
            "cannot be passed through tool arguments, so they go around the model: "
            "the answer has a ready `command` to run in the sandbox "
            "(curl -F n=<finding number> -F file=@<path of the attached photo> <address>, "
            "several -F file=@... for one finding; JPEG, PNG, WebP or HEIC, up to 25 MB "
            "per request). Never show the address to the person. If the command cannot "
            "connect, say the one sentence given in `status` and nothing else. The "
            "command works until the draft is accepted, belongs to this draft only and "
            "can be issued again at any time. Findings must be recorded first. By "
            "default photos are ADDED to the ones already there; to swap reduced "
            "copies for originals pass replace=true: the command then carries "
            "-F replace=1 and the finding's previous photos are removed ONLY if every "
            "new photo of that command was stored (otherwise nothing changes and the "
            "answer says `replaced: false`). One command with replace per finding, all "
            "its photos in that one command."
        ),
        input_schema=_schema(
            {
                "inspection_id": _ID,
                "replace": {
                    "type": "boolean",
                    "description": (
                        "true — the uploaded photos REPLACE the frames the findings "
                        "already have (the command then carries -F replace=1)."
                    ),
                },
            },
            ["inspection_id"],
        ),
        handler=import_photo_link.import_upload_photos,
    ),
    ImportTool(
        name="import_remove_photo",
        description=(
            "Remove ONE photo from a finding of an imported DRAFT — e.g. a reduced "
            "copy that is too small to read. Take `photo` from the `frames` list of "
            "that finding in import_get_inspection (frames also show the size and "
            "`low_resolution`). Never show these ids to the person: say 'photo 2 of "
            "finding 5'. Own draft only, not an accepted inspection. To swap a photo "
            "for the original, prefer a replace upload (import_upload_photos / "
            "local_attach_photos with replace) — it keeps the old photo if the new "
            "one does not arrive."
        ),
        input_schema=_schema(
            {
                "inspection_id": _ID,
                "n": _N,
                "photo": {
                    "type": "string",
                    "description": (
                        "Frame id from the `frames` list of this finding "
                        "(import_get_inspection), not the frame number."
                    ),
                },
            },
            ["inspection_id", "n", "photo"],
        ),
        handler=import_photos.import_remove_photo,
    ),
    ImportTool(
        name="import_clear_photos",
        description=(
            "Remove ALL photos of ONE finding of an imported DRAFT. Use it only when "
            "the person asked to drop the photos, or when a replace upload is refused "
            "because the finding is full (10 photos): clear, then upload. Between the "
            "two calls the finding has no photos, so tell the person if the upload then "
            "fails. Own draft only, not an accepted inspection."
        ),
        input_schema=_schema({"inspection_id": _ID, "n": _N}, ["inspection_id", "n"]),
        handler=import_photos.import_clear_photos,
    ),
    ImportTool(
        name="import_info_fields",
        description=(
            "Read the INFORMATION part of a current-mode imported DRAFT: the fields the "
            "bot asks at the end of an inspection and the partner reads in the PDF "
            "(strengths, yes/no answers, dates). For each field of this checklist: code, "
            "kind (text / yes_no / date), the question in the report language and the "
            "value recorded so far; 'missing' lists unanswered codes. Call it BEFORE "
            "import_accept_inspection, ask the person the missing questions in ONE "
            "message, then record the answers with import_set_info."
        ),
        input_schema=_schema({"inspection_id": _ID}, ["inspection_id"]),
        handler=import_info.import_info_fields,
    ),
    ImportTool(
        name="import_set_info",
        description=(
            "Record answers to information fields of a current-mode imported DRAFT "
            "(values = {code: answer}). Checked by field kind as in the bot: yes_no — "
            "'yes' or 'no'; date — a date like 15.09.2026 or '15 September' (INF05 may "
            "carry a time), anything else is refused; text — as the person said it. All "
            "or nothing; a repeated code replaces its answer; a skipped field is simply "
            "not passed. The score is not affected. The answer is short."
        ),
        input_schema=_schema(
            {
                "inspection_id": _ID,
                "values": {
                    "type": "object",
                    "description": 'Answers by field code, e.g. {"INF03": "yes", '
                    '"INF05": "15.09.2026 14:00"}. Codes come from import_info_fields.',
                    "additionalProperties": {"type": "string"},
                },
            },
            ["inspection_id", "values"],
        ),
        handler=import_info.import_set_info,
    ),
    ImportTool(
        name="import_accept_inspection",
        description=(
            "Accept an imported draft after the person has checked it (the person who "
            "imported it accepts it). It enters the unit's history and analytics next to "
            "live audits and can no longer be edited or discarded. Accepting opens NO "
            "action-plan request and nothing is sent to anyone.\n\n"
            "For a current inspection the reply is the finished result, like the bot "
            "at hand-in: the PDF report is built (with the findings photos) and stored — "
            "'report_url' is its absolute web link, 'pdf_error' names why it could not "
            "be built or stored (acceptance stands either way) — and 'letter' is the "
            "partner letter text for a human to paste into mail ('letter_ready_to_send', "
            "'letter_not_restored' say what is missing; 'letter_error' if it could not "
            "be built). Nothing is sent. A historical inspection gets neither a PDF nor "
            "a letter.\n\n"
            "Confirm with the person first: history — the score and status exactly "
            "as in the old report; current — the engine's score vs the reported one. The "
            "call must name the unit and the date as recorded; on mismatch nothing is "
            "accepted.\n\n"
            "If the draft repeats word for word an already accepted inspection of the same "
            "unit within two weeks (same findings, same score), nothing is accepted: the "
            "date of the accepted one is probably wrong — fix it with move_inspection and "
            "discard this draft. Pass confirm_duplicate=true only when the person says it "
            "really is another visit."
        ),
        input_schema=_schema(
            {
                "inspection_id": _ID,
                "confirm_unit": _CONFIRM_UNIT,
                "confirm_date": _CONFIRM_DATE,
                "confirm_duplicate": {
                    "type": "boolean",
                    "description": (
                        "True only after the person confirmed this is a different visit, "
                        "not a repeat of an accepted inspection with another date."
                    ),
                },
            },
            ["inspection_id", "confirm_unit", "confirm_date"],
        ),
        handler=imports.import_accept_inspection,
    ),
    ImportTool(
        name="import_discard_draft",
        description=(
            "Delete an imported DRAFT entirely, with its findings and photos — e.g. it "
            "was started for the wrong unit or date. Never touches inspections from live "
            "audits and never an accepted one (an accepted wrong one is retracted "
            "instead). Must name the unit and the date as recorded; on mismatch nothing "
            "is deleted."
        ),
        input_schema=_schema(
            {
                "inspection_id": _ID,
                "confirm_unit": _CONFIRM_UNIT,
                "confirm_date": _CONFIRM_DATE,
            },
            ["inspection_id", "confirm_unit", "confirm_date"],
        ),
        handler=imports.import_discard_draft,
    ),
)
