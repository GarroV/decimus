"""UI for internal questionnaires; questionnaire content carries its own language."""

_TRANSLATIONS = {
    "checklist": {"ru": "Чек-лист", "en": "Checklist"},
    "period": {"ru": "Период", "en": "Period"},
    "period.all": {"ru": "Весь период", "en": "All time"},
    "period.month": {"ru": "Этот месяц", "en": "This month"},
    "period.days30": {"ru": "Последние 30 дней", "en": "Last 30 days"},
    "period.custom": {"ru": "Выбрать даты", "en": "Custom dates"},
    "date_from": {"ru": "С", "en": "From"},
    "date_to": {"ru": "По", "en": "To"},
    "apply": {"ru": "Показать", "en": "Show"},
    "reset": {"ru": "Сбросить", "en": "Reset"},
    "new_run": {"ru": "Начать проверку", "en": "Start checklist"},
    "close": {"ru": "Закрыть", "en": "Close"},
    "author": {"ru": "Сотрудник", "en": "Employee"},
    "object": {"ru": "Объект", "en": "Subject"},
    "date": {"ru": "Дата", "en": "Date"},
    "empty_filtered": {
        "ru": "За выбранный период проверок нет",
        "en": "No runs for the selected period",
    },
    "empty_hint": {
        "ru": "Выберите другой чек-лист или период.",
        "en": "Choose another checklist or period.",
    },
    "err.period": {
        "ru": "Проверьте даты: начало периода должно быть не позже окончания.",
        "en": "Check the dates: the start must not be later than the end.",
    },
    "title": {"ru": "Дополнительные чек-листы", "en": "Additional checklists"},
    "constructor": {"ru": "Конструктор чек-листов", "en": "Checklist builder"},
    "scored": {"ru": "Проверки пиццерий", "en": "Pizzeria inspections"},
    "templates": {"ru": "Шаблоны", "en": "Templates"},
    "results": {"ru": "Результаты", "en": "Results"},
    "new": {"ru": "Новый чек-лист", "en": "New checklist"},
    "start": {"ru": "Начать", "en": "Start"},
    "continue": {"ru": "Продолжить", "en": "Continue"},
    "open": {"ru": "Открыть", "en": "Open"},
    "back": {"ru": "Назад", "en": "Back"},
    "save": {"ru": "Сохранить", "en": "Save"},
    "saved": {"ru": "Сохранено", "en": "Saved"},
    "publish": {"ru": "Опубликовать", "en": "Publish"},
    "published": {"ru": "Опубликован", "en": "Published"},
    "publish_confirm": {
        "ru": "Опубликовать сохранённую версию для новых проверок?",
        "en": "Publish the saved version for new runs?",
    },
    "archive": {"ru": "Убрать из запуска", "en": "Hide from launch"},
    "archived": {"ru": "Снят с запуска", "en": "Hidden from launch"},
    "draft": {"ru": "Черновик", "en": "Draft"},
    "finish": {"ru": "Завершить проверку", "en": "Finish checklist"},
    "finish_confirm": {
        "ru": "Завершить проверку? После завершения ответы доступны только для чтения.",
        "en": "Finish this run? Completed answers will be read-only.",
    },
    "finished": {"ru": "Завершена", "en": "Completed"},
    "running": {"ru": "В работе", "en": "In progress"},
    "all": {"ru": "Все", "en": "All"},
    "name": {"ru": "Название", "en": "Title"},
    "description": {"ru": "Описание", "en": "Description"},
    "context_label": {
        "ru": "Дополнительное поле при запуске (например, агрегатор)",
        "en": "Extra launch field (for example, aggregator)",
    },
    "subject": {"ru": "Объект проверки / страна / пиццерия", "en": "Subject / country / pizzeria"},
    "integration": {
        "ru": "Тип интеграции и посредник (если есть)",
        "en": "Integration type and intermediary (if any)",
    },
    "summary": {"ru": "Выводы и дальнейшие действия", "en": "Conclusions and next actions"},
    "group": {"ru": "Название группы", "en": "Group title"},
    "add_group": {"ru": "Добавить группу", "en": "Add group"},
    "add_item": {"ru": "Добавить пункт", "en": "Add item"},
    "question": {"ru": "Пункт проверки", "en": "Checkpoint"},
    "hint": {"ru": "Как проверить", "en": "How to check"},
    "example": {"ru": "Пример из исходного отчёта", "en": "Example from the source report"},
    "reference": {"ru": "Примеры и подсказки", "en": "Examples and guidance"},
    "references": {"ru": "Изображения для подсказки", "en": "Reference images"},
    "photos": {"ru": "Фото / скриншоты проверки", "en": "Run photos / screenshots"},
    "upload": {"ru": "Прикрепить изображение", "en": "Attach image"},
    "upload_first": {
        "ru": "Сначала сохраните чек-лист, затем добавьте изображения.",
        "en": "Save the checklist before attaching images.",
    },
    "remove": {"ru": "Убрать", "en": "Remove"},
    "remove_confirm": {
        "ru": "Убрать этот пункт или группу из черновика? Старые проверки сохранятся.",
        "en": "Remove this item or group from the draft? Existing runs will be preserved.",
    },
    "up": {"ru": "Выше", "en": "Move up"},
    "down": {"ru": "Ниже", "en": "Move down"},
    "required": {"ru": "Обязательный ответ", "en": "Required answer"},
    "kind": {"ru": "Тип ответа", "en": "Answer type"},
    "status": {"ru": "Результат проверки", "en": "Check result"},
    "text": {"ru": "Текст", "en": "Text"},
    "number": {"ru": "Число", "en": "Number"},
    "comment": {
        "ru": "Комментарий / детали / причина пропуска",
        "en": "Comment / details / reason for skipping",
    },
    "ok": {"ru": "В порядке", "en": "OK"},
    "issue": {"ru": "Есть проблема", "en": "Issue"},
    "not_checked": {"ru": "Не проверено", "en": "Not checked"},
    "na": {"ru": "Не применимо", "en": "Not applicable"},
    "unanswered": {"ru": "Нет ответа", "en": "No answer"},
    "progress": {"ru": "Заполнено", "en": "Answered"},
    "only_issues": {"ru": "Только проблемы и пропуски", "en": "Issues and skipped checks only"},
    "search": {"ru": "Объект, агрегатор или сотрудник", "en": "Subject, aggregator or employee"},
    "empty": {"ru": "Пока нет записей", "en": "No entries yet"},
    "scope": {
        "ru": "Внутренние проверки УК. Результаты сохраняются отдельно от оценок пиццерий.",
        "en": "Internal HQ checklists. Results are stored separately from pizzeria ratings.",
    },
    "unsaved": {"ru": "Есть несохранённые изменения", "en": "Unsaved changes"},
    "leave": {"ru": "Уйти без сохранения?", "en": "Leave without saving?"},
    "err.invalid": {
        "ru": "Проверьте поля: название и пункты не должны быть пустыми. Лимит — 200 "
        "пунктов и 16 изображений на пункт.",
        "en": "Check the fields: titles cannot be empty; limit 200 items and 16 images per item.",
    },
    "err.empty": {
        "ru": "Для публикации добавьте хотя бы одну группу с пунктами.",
        "en": "Add at least one group with items before publishing.",
    },
    "err.conflict": {
        "ru": "Запись уже изменилась в другой вкладке. Скопируйте свои правки и откройте "
        "запись заново.",
        "en": "This record changed in another tab. Copy your changes and reopen it.",
    },
    "err.frozen": {
        "ru": "Проверка завершена. Её ответы больше не меняются.",
        "en": "This run is complete and read-only.",
    },
    "err.missing": {
        "ru": "Запись недоступна. Вернитесь к списку.",
        "en": "This entry is unavailable. Return to the list.",
    },
    "err.context": {
        "ru": "Заполните дополнительное поле проверки.",
        "en": "Fill in the extra launch field.",
    },
    "err.incomplete": {
        "ru": "Ответьте на обязательные пункты. Для проблем, пропусков и «не "
        "применимо» укажите причину в комментарии.",
        "en": "Answer required items. Add a comment for issues, skipped or not applicable checks.",
    },
    "err.number": {
        "ru": "В числовом поле укажите конечное число.",
        "en": "Enter a finite number in the numeric field.",
    },
    "err.rate": {
        "ru": "Слишком много запросов. Повторите позже.",
        "en": "Too many requests. Try again later.",
    },
    "err.failed": {
        "ru": "Не удалось сохранить. Ваши поля остаются на экране; повторите сохранение.",
        "en": "Could not save. Your fields remain on screen; try saving again.",
    },
    "err.image": {
        "ru": "Прикрепите JPEG, PNG или WebP до 10 МБ.",
        "en": "Attach a JPEG, PNG or WebP up to 10 MB.",
    },
    "more": {"ru": "Следующие 50", "en": "Next 50"},
    "previous": {"ru": "Предыдущие 50", "en": "Previous 50"},
}

ADDITIONAL_TEXTS = {
    "additional." + key: translations for key, translations in _TRANSLATIONS.items()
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
