"""Страны открытого демо отнесены к тем же кластерам, что дают миграции (#2479, D817)."""

from __future__ import annotations

import re
from pathlib import Path

from src.ratings.report import CLUSTERS as PAGE_CLUSTERS
from tools.open_demo_ratings import CLUSTERS, COUNTRIES

MIGRATIONS = Path(__file__).resolve().parent.parent / "src" / "db" / "migrations"
#: Миграции, расставляющие кластеры, в порядке применения.
ORDER = ("0048_ratings_clusters", "0072_ratings_clusters_four", "0154_ratings_clusters_six")
UPDATE = re.compile(
    r"update ratings\.countries set cluster = '(\w+)'\s*where code (?:=|in) \(?([^;]+?)\)?\s*;",
    re.S | re.I,
)


def _migrated() -> dict[str, str]:
    result: dict[str, str] = {}
    for name in ORDER:
        text = (MIGRATIONS / f"{name}.sql").read_text(encoding="utf-8")
        for cluster, codes in UPDATE.findall(text):
            for code in re.findall(r"'(\w+)'", codes):
                result[code] = cluster
    return result


def test_every_demo_country_has_a_cluster() -> None:
    assert set(CLUSTERS) == set(COUNTRIES)


def test_demo_clusters_are_real_clusters_of_the_quality_page() -> None:
    assert all(c in PAGE_CLUSTERS and c != "OTHER" for c in CLUSTERS.values())


def test_demo_clusters_match_what_migrations_assign_to_the_same_countries() -> None:
    assert _migrated()  # разбор миграций не молчит
    assert {code: _migrated()[code] for code in CLUSTERS} == CLUSTERS
