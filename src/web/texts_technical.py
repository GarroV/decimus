"""Technical condition report and comparison labels, RU/EN."""

TECHNICAL_TEXTS = {
    "technical.unit.search": {"ru": "Номер или название пиццерии", "en": "Pizzeria number or name"},
    "technical.unit.clear": {"ru": "Очистить выбор", "en": "Clear selection"},
    "technical.unit.empty": {
        "ru": "Ничего не найдено. Измените номер или название.",
        "en": "No matches. Change the number or name.",
    },
    "technical.unit.ambiguous": {
        "ru": "Выберите пиццерию из списка: найдено несколько совпадений.",
        "en": "Choose a pizzeria from the list: several matches were found.",
    },
    "technical.photos.title": {
        "ru": "Фотографии технического состояния",
        "en": "Technical condition photos",
    },
    "technical.photos.window": {
        "ru": (
            "Фотографии можно дополнить или заменить в течение 72 часов с первоначальной записи. "
            "Правки не продлевают этот срок; предыдущие фото сохраняются в истории."
        ),
        "en": (
            "Add or replace photos within 72 hours of the original record. "
            "Edits do not extend this window; previous photos remain in history."
        ),
    },
    "technical.photos.edit": {"ru": "Изменить фото", "en": "Edit photos"},
    "technical.photos.history": {"ru": "История фото", "en": "Photo history"},
    "technical.photos.history_note": {
        "ru": "Последние 20 версий и исходные фотографии. Отчёт проверки не изменяется.",
        "en": "The latest 20 versions and the original photos. The inspection report is preserved.",
    },
    "technical.photos.original": {"ru": "Исходные фотографии", "en": "Original photos"},
    "technical.photos.version": {"ru": "Версия {n}", "en": "Version {n}"},
    "technical.photos.photo": {
        "ru": "Фото технического состояния",
        "en": "Technical condition photo",
    },
    "technical.photos.back": {
        "ru": "К техническому состоянию",
        "en": "Back to technical condition",
    },
    "technical.photos.deadline": {"ru": "Можно редактировать до", "en": "Editable until"},
    "technical.photos.keep": {
        "ru": (
            "Оставьте отмеченными нужные фото. "
            "Чтобы заменить фото, снимите отметку и загрузите новое."
        ),
        "en": (
            "Keep the photos you need checked. To replace a photo, uncheck it and upload a new one."
        ),
    },
    "technical.photos.retain": {"ru": "Оставить", "en": "Keep"},
    "technical.photos.add": {"ru": "Добавить фотографии", "en": "Add photos"},
    "technical.photos.limits": {
        "ru": (
            "До 12 новых фото за раз: не более 12 МБ на файл и 25 МБ суммарно. "
            "Должна остаться хотя бы одна фотография."
        ),
        "en": (
            "Up to 12 new photos at once: 12 MB per file and 25 MB total. "
            "At least one photo must remain."
        ),
    },
    "technical.photos.confirm": {
        "ru": "Подтверждаю новую подборку фотографий",
        "en": "I confirm the new photo selection",
    },
    "technical.photos.save": {"ru": "Сохранить фотографии", "en": "Save photos"},
    "technical.photos.saved": {
        "ru": "Фотографии сохранены. Исходный срок редактирования не изменился.",
        "en": "Photos saved. The original editing deadline has not changed.",
    },
    "technical.photos.closed": {
        "ru": (
            "Редактирование недоступно: 72 часа истекли или время первоначальной записи "
            "не зафиксировано. История доступна для просмотра."
        ),
        "en": (
            "Editing is unavailable: 72 hours have elapsed or the original timestamp "
            "was not recorded. History is still available."
        ),
    },
    "technical.photos.readonly": {
        "ru": "У вашей роли есть доступ только к просмотру фотографий.",
        "en": "Your role can only view photos.",
    },
    "technical.photos.conflict": {
        "ru": "Фотографии уже изменены. Обновите страницу перед сохранением.",
        "en": "Photos have changed. Reload the page before saving.",
    },
    "technical.photos.invalid": {
        "ru": (
            "Проверьте подборку: оставьте или добавьте хотя бы одно фото и подтвердите сохранение."
        ),
        "en": "Check the selection: keep or add at least one photo and confirm saving.",
    },
    "technical.photos.size": {
        "ru": "Фотографии слишком большие: до 12 МБ на файл и 25 МБ суммарно.",
        "en": "Photos are too large: 12 MB per file and 25 MB total.",
    },
    "technical.photos.failed": {
        "ru": "Фотографии не сохранены. Проверьте формат изображений и повторите попытку.",
        "en": "Photos were not saved. Check the image format and try again.",
    },
    "technical.unit": {"ru": "Пиццерия", "en": "Pizzeria"},
    "technical.choose_unit": {"ru": "Выберите пиццерию", "en": "Choose a pizzeria"},
    "technical.choose_hint": {
        "ru": "Выберите пиццерию, чтобы посмотреть оборудование и историю осмотров.",
        "en": "Choose a pizzeria to view equipment readings and inspection history.",
    },
    "technical.zone": {"ru": "Зона", "en": "Zone"},
    "technical.all_zones": {"ru": "Все зоны", "en": "All zones"},
    "technical.show": {"ru": "Показать", "en": "Show"},
    "technical.cooling": {"ru": "Холодильники", "en": "Refrigeration"},
    "technical.cooling_empty": {
        "ru": "В последних проверках нет записей о холодильном оборудовании.",
        "en": "No refrigeration records in the recent inspections.",
    },
    "technical.reading": {"ru": "Результат осмотра", "en": "Observation"},
    "technical.temperature": {"ru": "Температура", "en": "Temperature"},
    "technical.date": {"ru": "Дата", "en": "Date"},
    "technical.history": {"ru": "Осмотры по зонам", "en": "Inspections by zone"},
    "technical.history_empty": {
        "ru": "В последних проверках техническое состояние не фиксировалось.",
        "en": "The recent inspections contain no technical condition data.",
    },
    "technical.load_failed": {
        "ru": "Не удалось загрузить техническое состояние. Обновите страницу.",
        "en": "Technical condition could not be loaded. Reload the page.",
    },
    "technical.matrix.ok": {"ru": "Исправно", "en": "Working"},
    "technical.matrix": {
        "ru": "История технического состояния",
        "en": "Technical condition history",
    },
    "technical.matrix.point": {"ru": "Контрольная точка", "en": "Checkpoint"},
    "technical.matrix.absent": {"ru": "Нет данных", "en": "No data"},
    "technical.matrix.note": {
        "ru": (
            "Эта проверка и до пяти предыдущих принятых проверок. "
            "Нет данных — пункт тогда не проверялся явно."
        ),
        "en": (
            "This inspection and up to five previous accepted inspections. "
            "No data means no explicit check was recorded."
        ),
    },
    "refusal.domain.accept_technical_pending": {
        "ru": "Повторно подтвердите технические пункты после правки связанных записей.",
        "en": "Reconfirm the technical checkpoints after editing their linked records.",
    },
    "technical.confirm": {"ru": "Подтвердить ответ", "en": "Confirm answer"},
    "technical.reviewed": {
        "ru": "Я проверил пункт и подтверждаю выбранный ответ",
        "en": "I checked this checkpoint and confirm the selected answer",
    },
    "technical.answer": {"ru": "Результат осмотра", "en": "Inspection result"},
    "technical.reason": {"ru": "Причина / комментарий", "en": "Reason / comment"},
    "technical.evidence": {"ru": "Связанная запись", "en": "Linked record"},
    "technical.saved": {"ru": "Ответ подтверждён", "en": "Answer confirmed"},
    "technical.failed": {
        "ru": "Ответ не сохранён. Проверьте результат, связанную запись и причину неприменимости.",
        "en": "Answer not saved. Check the result, linked record and reason for non-applicability.",
    },
    "technical.title": {"ru": "Техническое состояние", "en": "Technical condition"},
    "technical.absent": {
        "ru": "В этой проверке явное подтверждение технического состояния не собиралось.",
        "en": "This inspection did not collect explicit technical confirmations.",
    },
    "technical.coverage": {
        "ru": "Проверено {checked} из {total}",
        "en": "Checked {checked} of {total}",
    },
    "technical.note": {
        "ru": "Подтверждения относятся к дате проверки. Нарушения учтены в записях один раз.",
        "en": (
            "Confirmations describe the inspection date. "
            "Violations are counted once in the records."
        ),
    },
    "technical.pending": {"ru": "Не проверено", "en": "Not checked"},
    "technical.ok": {"ru": "Проверено — исправно", "en": "Checked — working"},
    "technical.issue": {"ru": "Нарушение", "en": "Violation"},
    "technical.na": {"ru": "—", "en": "—"},
    "technical.recorded": {"ru": "Данные зафиксированы", "en": "Evidence recorded"},
    "technical.finding": {"ru": "Запись № {n}", "en": "Record #{n}"},
    "technical.previous": {
        "ru": "Предыдущая проверка: {date}",
        "en": "Previous inspection: {date}",
    },
    "technical.no_previous": {
        "ru": "Предыдущей проверки для сравнения нет.",
        "en": "No previous inspection to compare.",
    },
    "technical.previous_absent": {
        "ru": "В предыдущей проверке эти данные не собирались.",
        "en": "The previous inspection did not collect these data.",
    },
    "technical.previous_failed": {
        "ru": "Сравнение сейчас недоступно. Результаты этой проверки показаны ниже.",
        "en": "Comparison is unavailable. This inspection's results are shown below.",
    },
    "technical.fixed": {"ru": "Исправлено", "en": "Fixed"},
    "technical.new_issue": {"ru": "Новое нарушение", "en": "New violation"},
    "technical.persists": {"ru": "Нарушение сохраняется", "en": "Violation persists"},
    "technical.unchanged": {"ru": "Без изменений", "en": "Unchanged"},
    "technical.uncompared": {"ru": "Нет сопоставимого ответа", "en": "No comparable answer"},
    "technical.details": {"ru": "Все контрольные точки", "en": "All checkpoints"},
}
