"""UI for internal questionnaires; questionnaire content carries its own language."""

_PAIRS = {
    "checklist": ("Чек-лист", "Checklist"),
    "period": ("Период", "Period"),
    "period.all": ("Весь период", "All time"),
    "period.month": ("Этот месяц", "This month"),
    "period.days30": ("Последние 30 дней", "Last 30 days"),
    "period.custom": ("Выбрать даты", "Custom dates"),
    "date_from": ("С", "From"),
    "date_to": ("По", "To"),
    "apply": ("Показать", "Show"),
    "reset": ("Сбросить", "Reset"),
    "new_run": ("Начать проверку", "Start checklist"),
    "close": ("Закрыть", "Close"),
    "author": ("Сотрудник", "Employee"),
    "object": ("Объект", "Subject"),
    "date": ("Дата", "Date"),
    "empty_filtered": ("За выбранный период проверок нет", "No runs for the selected period"),
    "empty_hint": ("Выберите другой чек-лист или период.", "Choose another checklist or period."),
    "err.period": (
        "Проверьте даты: начало периода должно быть не позже окончания.",
        "Check the dates: the start must not be later than the end.",
    ),
    "title": ("Дополнительные чек-листы", "Additional checklists"),
    "constructor": ("Конструктор чек-листов", "Checklist builder"),
    "scored": ("Проверки пиццерий", "Pizzeria inspections"),
    "templates": ("Шаблоны", "Templates"),
    "results": ("Результаты", "Results"),
    "new": ("Новый чек-лист", "New checklist"),
    "start": ("Начать", "Start"),
    "continue": ("Продолжить", "Continue"),
    "open": ("Открыть", "Open"),
    "back": ("Назад", "Back"),
    "save": ("Сохранить", "Save"),
    "saved": ("Сохранено", "Saved"),
    "publish": ("Опубликовать", "Publish"),
    "published": ("Опубликован", "Published"),
    "publish_confirm": (
        "Опубликовать сохранённую версию для новых проверок?",
        "Publish the saved version for new runs?",
    ),
    "archive": ("Убрать из запуска", "Hide from launch"),
    "archived": ("Снят с запуска", "Hidden from launch"),
    "draft": ("Черновик", "Draft"),
    "finish": ("Завершить проверку", "Finish checklist"),
    "finish_confirm": (
        "Завершить проверку? После завершения ответы доступны только для чтения.",
        "Finish this run? Completed answers will be read-only.",
    ),
    "finished": ("Завершена", "Completed"),
    "running": ("В работе", "In progress"),
    "all": ("Все", "All"),
    "name": ("Название", "Title"),
    "description": ("Описание", "Description"),
    "context_label": (
        "Дополнительное поле при запуске (например, агрегатор)",
        "Extra launch field (for example, aggregator)",
    ),
    "subject": ("Объект проверки / страна / пиццерия", "Subject / country / pizzeria"),
    "integration": (
        "Тип интеграции и посредник (если есть)",
        "Integration type and intermediary (if any)",
    ),
    "summary": ("Выводы и дальнейшие действия", "Conclusions and next actions"),
    "group": ("Название группы", "Group title"),
    "add_group": ("Добавить группу", "Add group"),
    "add_item": ("Добавить пункт", "Add item"),
    "question": ("Пункт проверки", "Checkpoint"),
    "hint": ("Как проверить", "How to check"),
    "example": ("Пример из исходного отчёта", "Example from the source report"),
    "reference": ("Примеры и подсказки", "Examples and guidance"),
    "references": ("Изображения для подсказки", "Reference images"),
    "photos": ("Фото / скриншоты проверки", "Run photos / screenshots"),
    "upload": ("Прикрепить изображение", "Attach image"),
    "upload_first": (
        "Сначала сохраните чек-лист, затем добавьте изображения.",
        "Save the checklist before attaching images.",
    ),
    "remove": ("Убрать", "Remove"),
    "remove_confirm": (
        "Убрать этот пункт или группу из черновика? Старые проверки сохранятся.",
        "Remove this item or group from the draft? Existing runs will be preserved.",
    ),
    "up": ("Выше", "Move up"),
    "down": ("Ниже", "Move down"),
    "required": ("Обязательный ответ", "Required answer"),
    "kind": ("Тип ответа", "Answer type"),
    "status": ("Результат проверки", "Check result"),
    "text": ("Текст", "Text"),
    "number": ("Число", "Number"),
    "comment": (
        "Комментарий / детали / причина пропуска",
        "Comment / details / reason for skipping",
    ),
    "ok": ("В порядке", "OK"),
    "issue": ("Есть проблема", "Issue"),
    "not_checked": ("Не проверено", "Not checked"),
    "na": ("Не применимо", "Not applicable"),
    "unanswered": ("Нет ответа", "No answer"),
    "progress": ("Заполнено", "Answered"),
    "only_issues": ("Только проблемы и пропуски", "Issues and skipped checks only"),
    "search": ("Объект, агрегатор или сотрудник", "Subject, aggregator or employee"),
    "empty": ("Пока нет записей", "No entries yet"),
    "scope": (
        "Внутренние проверки УК. Результаты сохраняются отдельно от оценок пиццерий.",
        "Internal HQ checklists. Results are stored separately from pizzeria ratings.",
    ),
    "unsaved": ("Есть несохранённые изменения", "Unsaved changes"),
    "leave": ("Уйти без сохранения?", "Leave without saving?"),
    "err.invalid": (
        "Проверьте поля: название и пункты не должны быть пустыми. "
        "Лимит — 200 пунктов и 16 изображений на пункт.",
        "Check the fields: titles cannot be empty; limit 200 items and 16 images per item.",
    ),
    "err.empty": (
        "Для публикации добавьте хотя бы одну группу с пунктами.",
        "Add at least one group with items before publishing.",
    ),
    "err.conflict": (
        "Запись уже изменилась в другой вкладке. Скопируйте свои правки и откройте запись заново.",
        "This record changed in another tab. Copy your changes and reopen it.",
    ),
    "err.frozen": (
        "Проверка завершена. Её ответы больше не меняются.",
        "This run is complete and read-only.",
    ),
    "err.missing": (
        "Запись недоступна. Вернитесь к списку.",
        "This entry is unavailable. Return to the list.",
    ),
    "err.context": ("Заполните дополнительное поле проверки.", "Fill in the extra launch field."),
    "err.incomplete": (
        "Ответьте на обязательные пункты. "
        "Для проблем, пропусков и «не применимо» укажите причину в комментарии.",
        "Answer required items. Add a comment for issues, skipped or not applicable checks.",
    ),
    "err.number": (
        "В числовом поле укажите конечное число.",
        "Enter a finite number in the numeric field.",
    ),
    "err.rate": ("Слишком много запросов. Повторите позже.", "Too many requests. Try again later."),
    "err.failed": (
        "Не удалось сохранить. Ваши поля остаются на экране; повторите сохранение.",
        "Could not save. Your fields remain on screen; try saving again.",
    ),
    "err.image": (
        "Прикрепите JPEG, PNG или WebP до 10 МБ.",
        "Attach a JPEG, PNG or WebP up to 10 MB.",
    ),
    "more": ("Следующие 50", "Next 50"),
    "previous": ("Предыдущие 50", "Previous 50"),
}

ADDITIONAL_TEXTS = {
    "additional." + key: {"ru": pair[0], "en": pair[1]} for key, pair in _PAIRS.items()
}
ADDITIONAL_TEXTS["tour.section.additional"] = {
    "ru": "Внутренние чек-листы УК и сохранённые результаты",
    "en": "Internal HQ questionnaires and saved results",
}


def texts(lang: str) -> dict[str, str]:
    return {
        key.removeprefix("additional."): value.get(lang, value["en"])
        for key, value in ADDITIONAL_TEXTS.items()
    }
