import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import en from "./en.json";
import zh from "./zh.json";

export const SUPPORTED_LANGUAGES = ["zh", "en"];

export const normalizeLanguage = (language) =>
  String(language || "").toLowerCase().startsWith("en") ? "en" : "zh";

i18n
  .use(initReactI18next)
  .init({
    resources: {
      en: { translation: en },
      zh: { translation: zh },
    },
    lng: "zh",
    fallbackLng: "zh",
    supportedLngs: SUPPORTED_LANGUAGES,
    nonExplicitSupportedLngs: true,
    load: "languageOnly",
    returnNull: false,
    interpolation: {
      escapeValue: false,
    },
  });

export default i18n;
