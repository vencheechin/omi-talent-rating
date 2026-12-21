// App shell: router, top bar, language switcher, session.
import * as i18n from "./i18n.js?v=02c589f05d4f";
import { t } from "./i18n.js?v=02c589f05d4f";
import { get, post, put, setToken, hasToken } from "./api.js?v=02c589f05d4f";
import { esc, errMsg } from "./ui.js?v=02c589f05d4f";
import { renderLogin } from "./views/login.js?v=02c589f05d4f";
import { renderList, renderReport } from "./views/assessments.js?v=02c589f05d4f";
import { renderDashboard } from "./views/dashboards.js?v=02c589f05d4f";
import { renderProfile } from "./views/profile.js?v=02c589f05d4f";
import { renderThreeSixty } from "./views/threesixty.js?v=02c589f05d4f";
import { renderHappiness } from "./views/happiness.js?v=02c589f05d4f";
import { renderOrg } from "./views/org.js?v=02c589f05d4f";
import { renderSettings } from "./views/settings.js?v=02c589f05d4f";
import { renderMyDashboard, renderHistory, renderMyHappiness } from "./views/my.js?v=02c589f05d4f";
import { renderTasks, renderWizard } from "./views/tasks.js?v=02c589f05d4f";
import { renderTeam } from "./views/team.js?v=02c589f05d4f";
import { renderAdmin } from "./views/admin.js?v=02c589f05d4f";

const ctx = { me: null, meta: null };
const root = document.getElementById("app");

// [pattern, view, nav id, portal]. Portal "admin" pages need the ADMIN_PORTAL capability; the server
// checks every request again (V3.0 section 7), so this only decides which navigation to show.
const routes = [
  [/^#\/login$/, () => renderLogin, "", ""],
  [/^#\/me$/, () => renderMyDashboard, "me", "emp"],
  [/^#\/tasks$/, () => renderTasks, "tasks", "emp"],
  [/^#\/task\/(\d+)$/, () => renderWizard, "tasks", "emp"],
  [/^#\/history$/, () => renderHistory, "history", "emp"],
  [/^#\/my-happiness$/, () => renderMyHappiness, "myhappy", "emp"],
  [/^#\/team$/, () => renderTeam, "team", "emp"],
  [/^#\/assessment\/(\d+)$/, () => renderReport, "history", "any"],
  [/^#\/employee\/(\d+)$/, () => renderProfile, "profile", "any"],
  [/^#\/360\/(\d+)$/, () => renderThreeSixty, "profile", "any"],
  [/^#\/org\/(\w+)(?:\/(\d+))?$/, () => renderOrg, "org", "any"],
  [/^#\/dash\/(\w+)$/, () => renderDashboard, "dash", "reports"],
  [/^#\/admin(?:\/(\w+))?(?:\/(\d+))?$/, () => renderAdmin, "admin", "admin"],
  [/^#\/assessments$/, () => renderList, "a-assess", "admin"],
  [/^#\/happy\/(\w+)$/, () => renderHappiness, "a-happy", "admin"],
  [/^#\/settings$/, () => renderSettings, "a-settings", "admin"],
];

const can = (cap) => !!(ctx.me && ctx.me.caps && ctx.me.caps.includes(cap));

function defaultRoute() {
  return ctx.me && ctx.me.is_admin ? "#/admin" : "#/me";
}

function langSwitch() {
  return `<div class="lang" role="group" aria-label="Language">${i18n.LANGS.map((l) =>
    `<button type="button" data-lang="${l}" class="${l === i18n.getLang() ? "on" : ""}" aria-pressed="${l === i18n.getLang()}">${esc(t("lang." + l))}</button>`).join("")}</div>`;
}

function header(portal) {
  const me = ctx.me;
  const sw = me.is_admin
    ? (portal === "admin" ? `<a class="btn-ghost portal-sw" href="#/me">${esc(t("v3.portal.to_emp"))}</a>`
      : `<a class="btn-ghost portal-sw" href="#/admin">${esc(t("v3.portal.to_admin"))}</a>`) : "";
  return `<header class="top">
      <a class="brand" href="${portal === "admin" ? "#/admin" : "#/me"}"><span class="logo">OMI</span><span class="brand-t">${esc(t("app.short"))}
        <small class="portal-name">${esc(t(portal === "admin" ? "v3.portal.admin" : "v3.portal.emp"))}</small></span></a>
      ${portal === "admin" ? "" : `<nav class="mainnav" aria-label="${esc(t("v3.portal.emp"))}">${empNav()}</nav>`}
      <div class="top-r">
        ${sw}
        ${langSwitch()}
        <div class="who"><b>${esc(me.full_name)}</b><small>${esc(t("v3.level." + me.perm_level))}</small></div>
        <button type="button" class="btn-ghost" id="logout">${esc(t("nav.logout"))}</button>
      </div>
    </header>`;
}

let activeId = "";
function empNav() {
  const me = ctx.me;
  return [
    ["#/me", "v3.nav.me", "me"],
    ["#/tasks", "v3.nav.tasks", "tasks"],
    ["#/history", "v3.nav.history", "history"],
    ["#/employee/" + me.employee_id, "v3.nav.growth", "profile"],
    ["#/my-happiness", "v3.nav.myhappy", "myhappy"],
    me.has_team ? ["#/team", "v3.nav.team", "team"] : null,
    !me.is_admin && me.can_view_dashboards ? ["#/dash/distribution", "v3.nav.reports", "dash"] : null,
    ["#/org/structure", "nav.org", "org"],
  ].filter(Boolean).map(([h, k, id]) => `<a href="${h}" class="${activeId === id ? "on" : ""}"${activeId === id ? ' aria-current="page"' : ""}>${esc(t(k))}</a>`).join("");
}

export const ADMIN_NAV = [
  ["v3.grp.overview", [["#/admin", "v3.a.overview", "overview", "ADMIN_PORTAL"]]],
  ["v3.grp.manage", [["#/admin/employees", "v3.a.employees", "employees", "ADMIN_PORTAL"],
    ["#/admin/cycles", "v3.a.cycles", "cycles", "ADMIN_PORTAL"],
    ["#/assessments", "v3.a.assessments", "a-assess", "ADMIN_PORTAL"],
    ["#/admin/development", "v3.a.development", "development", "ADMIN_PORTAL"]]],
  ["v3.grp.analyse", [["#/admin/ninebox", "v3.a.ninebox", "ninebox", "ADMIN_PORTAL"],
    ["#/admin/360", "v3.a.360", "360", "ADMIN_PORTAL"],
    ["#/admin/culture", "v3.a.culture", "culture", "ADMIN_PORTAL"],
    ["#/dash/distribution", "v3.a.analytics", "dash", "ADMIN_PORTAL"],
    ["#/happy/heatmap", "v3.a.happiness", "a-happy", "HAPPINESS_AGGREGATE"],
    ["#/admin/reports", "v3.a.reports", "reports", "EXPORT"]]],
  ["v3.grp.configure", [["#/admin/questions", "v3.a.questions", "questions", "VIEW_CONFIG"],
    ["#/admin/scoring", "v3.a.scoring", "scoring", "VIEW_CONFIG"],
    ["#/admin/users", "v3.a.users", "users", "MANAGE_PERMISSIONS"],
    ["#/settings", "v3.a.settings", "a-settings", "ADMIN_PORTAL"],
    ["#/admin/audit", "v3.a.audit", "audit", "VIEW_AUDIT"]]],
];

function adminSide(active) {
  return `<nav class="side" aria-label="${esc(t("v3.portal.admin"))}">${ADMIN_NAV.map(([g, items]) => {
    const shown = items.filter((i) => can(i[3]));
    return shown.length ? `<div class="side-g"><span class="side-h">${esc(t(g))}</span>${shown.map(([h, k, id]) =>
      `<a href="${h}" class="${active === id ? "on" : ""}"${active === id ? ' aria-current="page"' : ""}>${esc(t(k))}</a>`).join("")}</div>` : "";
  }).join("")}</nav>`;
}

function shell(active, portal) {
  activeId = active;
  root.innerHTML = portal === "admin"
    ? `${header("admin")}<div class="adm">${adminSide(active)}<main id="main" class="main"></main></div>`
    : `${header("emp")}<main id="main" class="main"></main>`;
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
  if (ctx.me.must_change_password && hash !== "#/me") { location.hash = "#/me"; return; }
  for (const [re, view, navId, portalKind] of routes) {
    const m = hash.match(re);
    if (m && re.source !== "^#\\/login$") {
      // portal: admin pages in the Admin Portal; shared pages follow where the admin came from
      let portal = portalKind === "admin" ? "admin" : portalKind === "emp" ? "emp"
        : portalKind === "reports" ? (ctx.me.is_admin ? "admin" : "emp") : (ctx.lastPortal || "emp");
      if (portal === "admin" && !ctx.me.is_admin) portal = "emp";
      ctx.lastPortal = portal;
      let active = navId;
      if (navId === "admin") active = m[1] || "overview";
      if (navId === "profile" && hash !== "#/employee/" + ctx.me.employee_id && portal === "emp") active = "team";
      const main = shell(active, portal);
      bindLang(root);
      if ((portalKind === "admin" && !ctx.me.is_admin) || (portalKind === "reports" && !ctx.me.can_view_dashboards)) {
        main.innerHTML = `<section class="card no-access"><h1>${esc(t("v3.noaccess.title"))}</h1><p>${esc(t("v3.noaccess.body"))}</p>
          <a class="btn" href="#/me">${esc(t("v3.nav.me"))}</a></section>`;
        return;
      }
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
ctx.can = can;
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
