import { parentLocale } from "../shared/miniHost";
import { createContext, use, useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { en } from "./en";
import { ru, type Dictionary } from "./ru";

export type Lang = string;
export type Key = keyof Dictionary;
export type Params = Readonly<Record<string, string | number>>;

const DICTIONARIES: Record<Lang, Dictionary> = { en, ru };
export const LANGS = Object.keys(DICTIONARIES);
const STORAGE_KEY = "decimus-auditor-lang";

const isLang = (value: string | null): value is Lang => LANGS.some((l) => l === value);

/** Язык — параметр: `?lang=` в адресе, затем сохранённый выбор, затем язык платформы и английский. */
export function detectLang(search: string, stored: string | null, platform = "en"): Lang {
  const fromUrl = new URLSearchParams(search).get("lang");
  if (isLang(fromUrl)) return fromUrl;
  if (isLang(stored)) return stored;
  const language = (platform.split("-")[0] ?? "en").toLowerCase();
  return isLang(language) ? language : "en";
}

export function translate(lang: Lang, key: Key, params?: Params): string {
  const template = (DICTIONARIES[lang] ?? en)[key];
  if (!params) return template;
  return template.replace(/\{(\w+)\}/g, (whole, name: string) => String(params[name] ?? whole));
}

type I18n = {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (key: Key, params?: Params) => string;
};

const Context = createContext<I18n | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() =>
    detectLang(window.location.search, parentLocale() ?? window.localStorage.getItem(STORAGE_KEY), navigator.language),
  );
  const setLang = useCallback((next: Lang) => {
    window.localStorage.setItem(STORAGE_KEY, next);
    setLangState(next);
  }, []);
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  const value = useMemo<I18n>(
    () => ({ lang, setLang, t: (key, params) => translate(lang, key, params) }),
    [lang, setLang],
  );
  return <Context value={value}>{children}</Context>;
}

export function useI18n(): I18n {
  const value = use(Context);
  if (!value) throw new Error("useI18n вне I18nProvider");
  return value;
}
