/** Integration payload for the host dictionaries; language selection stays in its registry. */
import type { Copy } from './contracts';
export const en: Copy = {
  title: 'AI review', refresh: 'Refresh', recover: 'Request additional review', accept: 'Accept', reject: 'Reject', apply: 'Apply confirmed change',
  candidate: 'Dictionary candidate', code: 'Item code', propose: 'Propose synonym',
  error: 'AI review is unavailable. Manual recording and completion remain available.', stale: 'Observation changed. Refresh the review.',
  coverage: { no_support: 'AI does not support this source.', partial: 'Text reviewed partially.',
    pending: 'Text review pending.', checked: 'Text reviewed. Physical inspection is confirmed separately.', unavailable: 'AI unavailable; continue manually.' },
  status: { pending: 'Awaiting human decision', accepted_pending: 'Accepted; not yet applied',
    rejected: 'Rejected', applied: 'Applied', published: 'Published as a new dictionary version' },
};
export const ru: Copy = {
  title: 'Проверка ИИ', refresh: 'Обновить', recover: 'Запросить дополнительную проверку', accept: 'Принять', reject: 'Отклонить', apply: 'Применить подтверждённую правку',
  candidate: 'Кандидат в словарь', code: 'Код пункта', propose: 'Предложить синоним',
  error: 'Проверка ИИ недоступна. Ручная запись и завершение доступны.', stale: 'Наблюдение изменилось. Обновите проверку.',
  coverage: { no_support: 'ИИ не поддерживает этот источник.', partial: 'Текст проверен частично.',
    pending: 'Ожидается проверка текста.', checked: 'Текст проверен. Осмотр пункта подтверждается отдельно.', unavailable: 'ИИ недоступен; продолжайте вручную.' },
  status: { pending: 'Ожидает решения человека', accepted_pending: 'Принято; ещё не применено',
    rejected: 'Отклонено', applied: 'Применено', published: 'Опубликовано новой версией словаря' },
};
