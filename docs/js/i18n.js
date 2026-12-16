// Translation layer: every visible string goes through t(key). Dictionaries are served
// by /api/i18n/<lang> (from the translations table, sourced from i18n/*.json).
import { api } from "./api.js?v=9c8f8f932e26";

export const LANGS = ["en", "zh-Hans"];
const dicts = {};
let lang = localStorage.getItem("omi.lang") || guess();

function guess() {
  const n = (navigator.language || "en").toLowerCase();
  if (n.startsWith("zh")) return "zh-Hans";
  return "en";
}

export async function load(l) {
  if (!dicts[l]) {
    dicts[l] = await api("GET", "/api/i18n/" + encodeURIComponent(l));
  }
  return dicts[l];
}

export async function init() {
  if (lang === "zh-Hant") lang = "zh-Hans";
  if (!LANGS.includes(lang)) lang = "en";
  await Promise.all([load("en"), load(lang)]);
  document.documentElement.lang = lang;
}

export function getLang() { return lang; }

export async function setLang(l) {
  if (!LANGS.includes(l)) l = l && l.startsWith("zh") ? "zh-Hans" : "en";
  await load(l);
  lang = l;
  localStorage.setItem("omi.lang", l);
  document.documentElement.lang = l;
}

export function t(key, vars) {
  let s = (dicts[lang] && dicts[lang][key]) ?? (dicts.en && dicts.en[key]) ?? key;
  if (vars) for (const k in vars) s = s.split("{" + k + "}").join(vars[k]);
  return s;
}

export function has(key) { return !!(dicts[lang] && key in dicts[lang]); }
