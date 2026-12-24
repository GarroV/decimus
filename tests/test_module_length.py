"""Модуль в src/ не длиннее 1500 строк, а список исключений только сокращается (backlog#2021).

Ни формат, ни линт, ни типы длину файла не ограничивают, поэтому экраны, роутеры, словари
текстов и каталог MCP росли каждый в одном файле. Предел держится проверкой: шестой такой файл
не появится, а пять-шесть существующих режутся по швам (тексты по разделам, маршруты по группам,
бот по путям записи, каталог MCP по видам инструментов).

Исключения — словарь «файл → потолок». Потолок — текущая длина, округлённая вверх до сотни: файл
не растёт, но и мелкая правка не краснит проверку. Правило одностороннее:
- файл из списка перерос потолок — режьте, а не поднимайте потолок;
- файл из списка стал не длиннее предела — уберите строку из списка;
- потолок выше нужного (файл усох больше чем на сотню) — опустите потолок.
Базы не нужно. Проверка способна упасть: тест ниже подсовывает ей файл на 1501 строку.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"

#: Предел строк на модуль в `src/`.
MAX_LINES = 1500

#: Файлы, уже перерастившие предел: потолок только вниз. Режутся задачей backlog#2021.
CEILINGS: dict[str, int] = {
    "src/web/app.py": 3400,
    "src/mcp/catalogue.py": 2800,
    "src/bot/routers/record.py": 2600,
    "src/web/texts.py": 2100,
    "src/bot/texts.py": 2100,
    "src/db/queries.py": 1700,
}

#: На сколько строк потолок может быть выше фактической длины.
SLACK = 100


def line_count(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def violations(sizes: dict[str, int]) -> list[str]:
    """Нарушения по карте «путь → число строк». Чистая функция — на ней проверка проверки."""
    found: list[str] = []
    for rel, lines in sorted(sizes.items()):
        ceiling = CEILINGS.get(rel)
        if ceiling is None:
            if lines > MAX_LINES:
                found.append(f"{rel}: {lines} строк при пределе {MAX_LINES} — разрежьте по теме")
            continue
        if lines <= MAX_LINES:
            found.append(f"{rel}: {lines} строк, предел соблюдён — уберите из CEILINGS")
        elif lines > ceiling:
            found.append(f"{rel}: {lines} строк выше потолка {ceiling} — режьте, не поднимайте")
        elif ceiling - lines > SLACK:
            found.append(f"{rel}: потолок {ceiling} выше длины {lines} больше чем на {SLACK}")
    for rel in sorted(set(CEILINGS) - set(sizes)):
        found.append(f"{rel}: в CEILINGS есть, а файла нет — уберите")
    return found


def current_sizes() -> dict[str, int]:
    return {
        path.relative_to(ROOT).as_posix(): line_count(path) for path in sorted(SRC.rglob("*.py"))
    }


def test_no_module_over_limit_outside_ceilings() -> None:
    assert violations(current_sizes()) == []


def test_check_fails_on_a_too_long_new_module() -> None:
    sizes = {**current_sizes(), "src/new_module.py": MAX_LINES + 1}
    assert any("src/new_module.py" in v for v in violations(sizes))


def test_check_fails_when_listed_file_grows_past_its_ceiling() -> None:
    sizes = {**current_sizes(), "src/web/app.py": CEILINGS["src/web/app.py"] + 1}
    assert any("выше потолка" in v for v in violations(sizes))
