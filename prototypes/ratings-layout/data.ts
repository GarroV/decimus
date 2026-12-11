// Synthetic view data only. No business scores or thresholds are calculated here.
export type Section =
  | "overview"
  | "matrix"
  | "rs"
  | "rko"
  | "clients"
  | "maps"
  | "agg"
  | "risk"
  | "violations"
  | "compare"
  | "inspections";
export type Metric = "rs" | "rko";
export type Variant = "A" | "B" | "C";
export type Role = "hq" | "partner" | "control";
export type CountryCode = "RS" | "GE" | "AM" | "MD";
export type Period = "q4" | "nov" | "oct";
export type Unit = Readonly<{
  id: string;
  name: string;
  country: CountryCode;
  rs: number;
  rko: number;
  rsDelta: number;
  rkoDelta: number;
  google: number;
  yandex: number;
  wolt: number | null;
  glovo: number;
  cases: number;
  hard: number;
}>;
export const countries = [
  { code: "RS", name: "Сербия", developer: "Девелопер 1", cluster: "CEE" },
  { code: "GE", name: "Грузия", developer: "Девелопер 2", cluster: "CAUCASUS" },
  {
    code: "AM",
    name: "Армения",
    developer: "Девелопер 2",
    cluster: "CAUCASUS",
  },
  { code: "MD", name: "Молдова", developer: "Девелопер 3", cluster: "CEE" },
] as const;
export const sections: ReadonlyArray<{
  key: Section;
  title: string;
  group: string;
}> = [
  { key: "overview", title: "Обзор", group: "Главное" },
  { key: "risk", title: "Зона риска", group: "Главное" },
  { key: "rs", title: "Стандарты · РС", group: "Контроль качества" },
  { key: "rko", title: "Клиентский опыт · РКО", group: "Контроль качества" },
  { key: "matrix", title: "Сводная по неделям", group: "Контроль качества" },
  { key: "violations", title: "Нарушения", group: "Контроль качества" },
  { key: "clients", title: "Оценки клиентов", group: "Обратная связь" },
  { key: "maps", title: "Карты", group: "Обратная связь" },
  { key: "agg", title: "Агрегаторы", group: "Обратная связь" },
  { key: "compare", title: "Девелоперы и страны", group: "Подробности" },
  { key: "inspections", title: "Наши проверки", group: "Подробности" },
];
export const units: readonly Unit[] = [
  {
    id: "n2",
    name: "Northgate-2",
    country: "RS",
    rs: 83,
    rko: 84.5,
    rsDelta: -1,
    rkoDelta: -0.8,
    google: 4.3,
    yandex: 4.1,
    wolt: 8.7,
    glovo: 88,
    cases: 7,
    hard: 1,
  },
  {
    id: "l1",
    name: "Lakeside-1",
    country: "AM",
    rs: 78,
    rko: 78.1,
    rsDelta: -2,
    rkoDelta: -2.2,
    google: 4,
    yandex: 4.1,
    wolt: null,
    glovo: 83,
    cases: 8,
    hard: 1,
  },
  {
    id: "h1",
    name: "Hillcrest-1",
    country: "GE",
    rs: 97.8,
    rko: 97.7,
    rsDelta: 0.8,
    rkoDelta: 1.4,
    google: 4.9,
    yandex: 4.8,
    wolt: 9.8,
    glovo: 98.2,
    cases: 1,
    hard: 0,
  },
  {
    id: "n1",
    name: "Northgate-1",
    country: "RS",
    rs: 96.2,
    rko: 96.2,
    rsDelta: 2,
    rkoDelta: 0.8,
    google: 4.8,
    yandex: 4.7,
    wolt: 9.6,
    glovo: 96.5,
    cases: 3,
    hard: 0,
  },
  {
    id: "w1",
    name: "Westfield-1",
    country: "AM",
    rs: 94,
    rko: 93.2,
    rsDelta: 1.1,
    rkoDelta: 1.5,
    google: 4.8,
    yandex: 4.6,
    wolt: null,
    glovo: 95.4,
    cases: 2,
    hard: 0,
  },
  {
    id: "hb1",
    name: "Harbor Bay-1",
    country: "GE",
    rs: 89.8,
    rko: 89.3,
    rsDelta: -0.2,
    rkoDelta: 0.6,
    google: 4.5,
    yandex: 4.5,
    wolt: 9.2,
    glovo: 91.6,
    cases: 3,
    hard: 1,
  },
  {
    id: "ot1",
    name: "Old Town-1",
    country: "AM",
    rs: 87.8,
    rko: 87.9,
    rsDelta: 2.1,
    rkoDelta: 2.9,
    google: 4.6,
    yandex: 4.4,
    wolt: null,
    glovo: 93.7,
    cases: 5,
    hard: 0,
  },
  {
    id: "r1",
    name: "Riverside-1",
    country: "RS",
    rs: 85.8,
    rko: 85.1,
    rsDelta: 3,
    rkoDelta: 4.4,
    google: 4.4,
    yandex: 4.5,
    wolt: 9.1,
    glovo: 91.5,
    cases: 7,
    hard: 0,
  },
];
export const periods: Record<Period, string> = {
  q4: "IV квартал 2026",
  nov: "Ноябрь 2026",
  oct: "Октябрь 2026",
};
export const previous: Record<Period, string> = {
  q4: "III кварталу 2026",
  nov: "октябрю 2026",
  oct: "сентябрю 2026",
};
export const weekDates = [
  "28.09–04.10",
  "05.10–11.10",
  "12.10–18.10",
  "19.10–25.10",
  "26.10–01.11",
  "02.11–08.11",
  "09.11–15.11",
  "16.11–22.11",
  "23.11–29.11",
  "30.11–06.12",
  "07.12–13.12",
] as const;
export const weekScores = [
  88.2, 88.2, 88.2, 88.6, 88.6, 88.6, 88.6, 89.6, 89.6, 90.2, 90.2,
] as const;
export const rsDates = [
  "01.10–15.10",
  "16.10–31.10",
  "01.11–15.11",
  "16.11–30.11",
  "01.12–15.12",
];
export const rsScores = [88.2, 88.6, 88.9, 89.3, 90.1];
export const countrySeries: Record<string, readonly number[]> = {
  all: weekScores,
  RS: [87.3, 87.3, 87.3, 88.7, 88.7, 88, 88, 89.3, 89.3, 90.3, 90.3],
  GE: [93.5, 93.5, 93.5, 92, 92, 93, 93, 95, 95, 94, 94],
  AM: [85.7, 85.7, 85.7, 86.3, 86.3, 86.3, 86.3, 86.7, 86.7, 87.7, 87.7],
};
export const scopedCounts: Record<
  string,
  { rs: number; rko: number; rsHard: number; rkoHard: number }
> = {
  all: { rs: 165, rko: 36, rsHard: 2, rkoHard: 3 },
  RS: { rs: 63, rko: 13, rsHard: 0, rkoHard: 1 },
  GE: { rs: 27, rko: 10, rsHard: 1, rkoHard: 1 },
  AM: { rs: 75, rko: 13, rsHard: 1, rkoHard: 1 },
  CEE: { rs: 63, rko: 13, rsHard: 0, rkoHard: 1 },
  CAUCASUS: { rs: 102, rko: 23, rsHard: 2, rkoHard: 2 },
};
export type CountryRow = Readonly<{
  code: CountryCode;
  rs: number | null;
  rko: number | null;
  rsDelta: number | null;
  rkoDelta: number | null;
  cases: number | null;
  hard: number | null;
  count: number;
}>;
export const countryRows: readonly CountryRow[] = [
  {
    code: "RS",
    rs: 88.3,
    rko: 88.6,
    rsDelta: 2,
    rkoDelta: 1.5,
    cases: 13,
    hard: 1,
    count: 3,
  },
  {
    code: "GE",
    rs: 93.8,
    rko: 93.5,
    rsDelta: 0.3,
    rkoDelta: 1,
    cases: 10,
    hard: 1,
    count: 2,
  },
  {
    code: "AM",
    rs: 86.6,
    rko: 86.4,
    rsDelta: 0.6,
    rkoDelta: 0.7,
    cases: 13,
    hard: 1,
    count: 3,
  },
  {
    code: "MD",
    rs: null,
    rko: null,
    rsDelta: null,
    rkoDelta: null,
    cases: null,
    hard: null,
    count: 0,
  },
];
export const sampleSummary = {
  all: {
    q4: { rs: 89, rko: 89, rsDelta: 1, rkoDelta: 1.1 },
    nov: { rs: 89.1, rko: 89.2, rsDelta: 0.4, rkoDelta: 0.6 },
    oct: { rs: 88.7, rko: 88.6, rsDelta: 0.8, rkoDelta: 0.9 },
  },
  RS: {
    q4: { rs: 88.3, rko: 88.6, rsDelta: 2, rkoDelta: 1.5 },
    nov: { rs: 88.7, rko: 89.3, rsDelta: 1.4, rkoDelta: 1.3 },
    oct: { rs: 87.3, rko: 88, rsDelta: 0.6, rkoDelta: 0.2 },
  },
  GE: {
    q4: { rs: 93.8, rko: 93.5, rsDelta: 0.3, rkoDelta: 1 },
    nov: { rs: 94, rko: 94, rsDelta: 1, rkoDelta: 2 },
    oct: { rs: 93, rko: 92, rsDelta: 0.2, rkoDelta: -0.5 },
  },
  AM: {
    q4: { rs: 86.6, rko: 86.4, rsDelta: 0.6, rkoDelta: 0.7 },
    nov: { rs: 87, rko: 86.7, rsDelta: 1, rkoDelta: 0.7 },
    oct: { rs: 86, rko: 86, rsDelta: -0.8, rkoDelta: -0.3 },
  },
} as const;
export const issues = [
  {
    id: "storage",
    title: "Сырой продукт хранится над готовыми ингредиентами",
    level: "D2",
    rs: 28,
    rko: 7,
    share: "17,0%",
    change: 16,
    unit: "n2",
  },
  {
    id: "mark",
    title: "На открытом соусе нет даты вскрытия",
    level: "D1",
    rs: 36,
    rko: 13,
    share: "21,8%",
    change: 32,
    unit: "l1",
  },
  {
    id: "floor",
    title: "Пол в гостевом зале не убран к открытию",
    level: "D1",
    rs: 37,
    rko: 10,
    share: "22,4%",
    change: 29,
    unit: "r1",
  },
  {
    id: "hard",
    title: "Следы вредителей в сухом складе",
    level: "D3",
    rs: 2,
    rko: 1,
    share: "1,2%",
    change: 2,
    unit: "hb1",
  },
] as const;
export function countryName(code: string) {
  return countries.find((c) => c.code === code)?.name ?? code;
}
export function number(value: number | null, digits = 1) {
  return value === null
    ? "—"
    : value.toLocaleString("ru-RU", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      });
}
export function scopeUnits(
  country: string,
  role: Role,
  cluster: string,
  developer: string,
) {
  return units.filter(
    (u) =>
      (role !== "partner" || u.country === "RS") &&
      (country === "all" || u.country === country) &&
      (!cluster ||
        countries.find((c) => c.code === u.country)?.cluster === cluster) &&
      (!developer ||
        countries.find((c) => c.code === u.country)?.developer === developer),
  );
}
