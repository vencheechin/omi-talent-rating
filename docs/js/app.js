// App shell: router, top bar, language switcher, session.
import * as i18n from "./i18n.js?v=c9fd2cc70556";
import { t } from "./i18n.js?v=c9fd2cc70556";
import { get, post, put, setToken, hasToken } from "./api.js?v=c9fd2cc70556";
import { esc, errMsg } from "./ui.js?v=c9fd2cc70556";
import { renderLogin } from "./views/login.js?v=c9fd2cc70556";
import { renderList, renderReport } from "./views/assessments.js?v=c9fd2cc70556";
import { renderForm } from "./views/assess.js?v=c9fd2cc70556";
import { renderDashboard } from "./views/dashboards.js?v=c9fd2cc70556";
import { renderProfile } from "./views/profile.js?v=c9fd2cc70556";
import { renderThreeSixty } from "./views/threesixty.js?v=c9fd2cc70556";
import { renderHappiness } from "./views/happiness.js?v=c9fd2cc70556";
import { renderOrg } from "./views/org.js?v=c9fd2cc70556";
import { renderSettings } from "./views/settings.js?v=c9fd2cc70556";

const ctx = { me: null, meta: null };
const root = document.getElementById("app");

const routes = [
  [/^#\/login$/, () => renderLogin],
  [/^#\/assessments$/, () => renderList],
  [/^#\/assess\/new$/, () => renderForm],
  [/^#\/assessment\/(\d+)$/, () => renderReport],
  [/^#\/dash\/(\w+)$/, () => renderDashboard],
  [/^#\/employee\/(\d+)$/, () => renderProfile],
  [/^#\/360\/(\d+)$/, () => renderThreeSixty],
  [/^#\/happy\/(\w+)$/, () => renderHappiness],
  [/^#\/org\/(\w+)(?:\/(\d+))?$/, () => renderOrg],
  [/^#\/settings$/, () => renderSettings],
];

function defaultRoute() {
  return ctx.me && ctx.me.can_view_dashboards ? "#/dash/distribution" : "#/assessments";
}

function langSwitch() {
  return `<div class="lang" role="group" aria-label="Language">${i18n.LANGS.map((l) =>
    `<button type="button" data-lang="${l}" class="${l === i18n.getLang() ? "on" : ""}" aria-pressed="${l === i18n.getLang()}">${esc(t("lang." + l))}</button>`).join("")}</div>`;
}

function shell(active) {
  const me = ctx.me;
  const nav = [
    ["#/assessments", "nav.assessments", "assessments"],
    ["#/assess/new", "nav.new", "new"],
    me.can_view_dashboards ? ["#/dash/distribution", "nav.dashboards", "dash"] : null,
    ["#/happy/heatmap", "nav.happiness", "happy"],
    ["#/org/structure", "nav.org", "org"],
    ["CEO", "COO"].includes(me.role) ? ["#/settings", "nav.settings", "settings"] : null,
    ["#/employee/" + me.employee_id, "nav.profile", "profile"],
  ].filter(Boolean);
  root.innerHTML = `
    <header class="top">
      <a class="brand" href="${defaultRoute()}"><span class="logo">OMI</span><span class="brand-t">${esc(t("app.short"))}</span></a>
      <nav class="mainnav">${nav.map(([h, k, id]) => `<a href="${h}" class="${active === id ? "on" : ""}">${esc(t(k))}</a>`).join("")}</nav>
      <div class="top-r">
        ${langSwitch()}
        <div class="who"><b>${esc(me.full_name)}</b><small>${esc(t("role." + me.role))}</small></div>
        <button type="button" class="btn-ghost" id="logout">${esc(t("nav.logout"))}</button>
      </div>
    </header>
    <main id="main" class="main"></main>`;
  root.querySelector("#logout").onclick = async () => {
    try { await post("/api/logout"); } catch (e) { /* ignore */ }
    setToken(null); ctx.me = null; location.hash = "#/login";
  };
  return root.querySelector("#main");
}

function bindLang(container) {
  container.querySelectorAll("[data-lang]").forEach((b) => b.onclick = async () => {
    await i18n.setLang(b.dataset.lang);
    document.title = t("app.title");
    if (ctx.me) put("/api/me/lang", { lang: b.dataset.lang }).catch(() => {});
    route();   // re-render current view in the new language; views keep their own state
  });
}

async function route() {
  const hash = location.hash || "";
  document.title = t("app.title");
  if (!hasToken()) {
    if (hash !== "#/login") { location.hash = "#/login"; return; }
    root.innerHTML = `<div class="login-wrap"><div class="login-lang">${langSwitch()}</div><div id="main"></div></div>`;
    bindLang(root);
    return renderLogin(root.querySelector("#main"), [], Object.assign(ctx, { onLogin }));
  }
  try {
    if (!ctx.me) ctx.me = await get("/api/me");
    if (!ctx.meta) ctx.meta = await get("/api/meta");
  } catch (e) {
    if (!hasToken()) return route();
    root.innerHTML = `<p class="err-page">${esc(errMsg(e))}</p>`;
    return;
  }
  for (const [re, view] of routes) {
    const m = hash.match(re);
    if (m && re.source !== "^#\\/login$") {
      const active = hash.startsWith("#/settings") ? "settings" : hash.startsWith("#/org") ? "org" : hash.startsWith("#/happy") ? "happy" : hash.startsWith("#/dash") ? "dash" : hash.startsWith("#/assess/new") ? "new"
        : hash === "#/employee/" + ctx.me.employee_id ? "profile" : hash.startsWith("#/assess") ? "assessments" : "";
      const main = shell(active);
      bindLang(root);
      try {
        await view()(main, m.slice(1), ctx);
        bindLang(root);   // views may include their own language selector
      } catch (e) {
        console.error(e);
        main.innerHTML = `<p class="err-page">${esc(errMsg(e))}</p>`;
      }
      return;
    }
  }
  location.hash = defaultRoute();
}

async function onLogin(token) {
  setToken(token);
  ctx.me = await get("/api/me");
  ctx.meta = await get("/api/meta");
  if (ctx.me.preferred_lang && ctx.me.preferred_lang !== i18n.getLang() && !localStorage.getItem("omi.lang")) {
    await i18n.setLang(ctx.me.preferred_lang);
  }
  location.hash = defaultRoute();
}

ctx.refreshMeta = async () => { ctx.meta = await get("/api/meta"); };
ctx.langSwitch = (cls = "") => `<div class="lang-inline ${cls}"><span>${esc(t("common.language"))}</span>${langSwitch()}</div>`;

window.addEventListener("hashchange", route);
window.addEventListener("omi:logout", () => { ctx.me = null; location.hash = "#/login"; });

(async () => {
  try {
    await i18n.init();
  } catch (e) {
    root.innerHTML = `<p class="err-page">Can't reach the server.</p>`;
    return;
  }
  route();
})();
