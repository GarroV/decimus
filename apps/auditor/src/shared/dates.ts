/** Сегодняшняя дата в формате поля `<input type="date">`. */
export const today = (): string => new Date().toISOString().slice(0, 10);
