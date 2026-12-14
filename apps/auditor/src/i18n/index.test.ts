import { describe, expect, it } from "vitest";
import { en } from "./en";
import { detectLang, LANGS, translate, type Key } from ".";

describe("preview language registry", () => {
  it("uses the requested language, profile choice, platform and English fallback", () => {
    expect(detectLang("?lang=en", "ru", "ru-RU")).toBe("en");
    expect(detectLang("", "ru", "en-US")).toBe("ru");
    expect(detectLang("", null, "ru-RU")).toBe("ru");
    expect(detectLang("?lang=unknown", null, "unknown")).toBe("en");
    expect(translate("unknown", "app.subtitle")).toBe(en["app.subtitle"]);
  });

  it("has nonempty translations with matching placeholders in every registered language", () => {
    for (const lang of LANGS) {
      for (const key of Object.keys(en) as Key[]) {
        const text = translate(lang, key);
        expect(text.trim(), `${lang}: ${key}`).not.toBe("");
        expect(text.match(/\{\w+\}/g)?.sort()).toEqual(en[key].match(/\{\w+\}/g)?.sort());
      }
    }
  });
});
