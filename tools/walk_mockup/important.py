"""Twelve agreed checkpoints on synthetic codes, only in the review prototype."""

from __future__ import annotations


def prepare(seed: dict) -> None:
    definitions = [
        (
            "Вывеска и освещение",
            "Signage and lighting",
            "facade",
            "Осмотрите вывеску и наружное освещение: крепления целы, подсветка работает.",
        ),
        (
            "Безопасный вход",
            "Safe entrance",
            "facade",
            "Проверьте вход, ступени и поручни: проход безопасен и свободен.",
        ),
        (
            "Столы и стулья целы",
            "Tables and chairs intact",
            "dining",
            "Осмотрите столы и стулья: устойчивость, крепления, целостность поверхностей.",
        ),
        (
            "Пол и стены целы",
            "Floors and walls intact",
            "dining",
            "Осмотрите пол и стены: нет повреждений и опасных участков.",
        ),
        (
            "Печь работает исправно",
            "Oven operates correctly",
            "hot_kitchen",
            "Проверьте работу печи, органов управления и конвейера. Замечание подтвердите фото.",
        ),
        (
            "Электрика без повреждений",
            "Electrical fittings intact",
            "hot_kitchen",
            (
                "Осмотрите видимые кабели, розетки и выключатели: нет повреждений и "
                "открытых контактов."
            ),
        ),
        (
            "Вытяжка работает",
            "Extraction operates",
            "hot_kitchen",
            "Проверьте работу вытяжки и состояние доступных элементов.",
        ),
        (
            "Холодильное оборудование",
            "Refrigeration equipment",
            "fridge",
            (
                "Проверьте всё холодильное оборудование пиццерии: камеры, шкафы и "
                "столы. Оборудование работает, двери и уплотнители целы, нет наледи и "
                "протечек. В замечании укажите конкретное оборудование."
            ),
        ),
        (
            "Рабочие поверхности целы",
            "Work surfaces intact",
            "cold_kitchen",
            (
                "Осмотрите все рабочие поверхности: нет повреждений, устойчивость и "
                "крепления в порядке."
            ),
        ),
        (
            "Нет протечек",
            "No leaks",
            "dishwashing",
            "Проверьте видимые соединения водопровода, смесители и слив: протечек нет.",
        ),
        (
            "Эвакуационный выход свободен",
            "Emergency exit clear",
            "staff",
            "Проверьте, что эвакуационный выход и путь к нему свободны.",
        ),
        (
            "Шкафы и крепления целы",
            "Cabinets and mountings intact",
            "staff",
            "Осмотрите шкафы, полки и крепления: они целы и надёжно закреплены.",
        ),
    ]
    payload = seed["payload"]
    payload["unit"] = "Демо-1"
    zone_names = {
        "facade": "Фасад / прилегающая территория",
        "dining": "Зал ресторана / касса",
        "dry_storage": "Сухой склад",
        "freezer": "Морозильная камера",
        "fridge": "Холодильная камера",
        "hot_kitchen": "Горячий цех",
        "cold_kitchen": "Холодный цех",
        "dough": "Тестомесильный цех",
        "dishwashing": "Мойка / моповая",
        "staff": "Зона персонала",
    }
    for zone in payload["zones"]:
        zone["title"] = zone_names.get(zone["code"], zone["title"])
    checks = []
    for number, (ru, en, zone, guidance) in enumerate(definitions, 1):
        code = f"DEMO{number:02d}"
        payload["items"].append(
            {
                "code": code,
                "q": ru,
                "process": "Важные пункты",
                "label": f"Важные пункты {number}",
                "zones": [zone],
                "levels": ["D1"],
                "measure": False,
                "kind": "violation",
                "days": 14,
            }
        )
        checks.append(
            {
                "id": f"PREVIEW{number:02d}",
                "zone": zone,
                "title": ru,
                "title_ru": ru,
                "title_en": en,
                "guidance": guidance,
                "guidance_ru": guidance,
                "guidance_en": (
                    "Inspect the equipment and record its condition. For an issue, specify "
                    "the object and attach a photo."
                ),
                "item_codes": [code],
                "required": True,
                "requires_photo": False,
                "kind": "violation",
                "status": "pending",
                "terminal": False,
                "reason": "",
                "finding_numbers": [],
                "candidate_finding_numbers": [],
            }
        )
    payload["technical"] = {
        "enabled": True,
        "version": 1,
        "checks": checks,
        "total": 12,
        "checked": 0,
        "pending": 12,
        "required_pending": 12,
    }
    payload["key"] += "_important_v1"
    payload["app"]["version"] = "important-preview"
