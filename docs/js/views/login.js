// Sign-in. Production: Employee ID + password (checked on the server; company SSO can replace this).
// Public demo only: a password-free account picker, one test account per permission level.
import { t } from "../i18n.js?v=176f461dd3fd";
import { get, post } from "../api.js?v=176f461dd3fd";
import { esc, errMsg, posLabel } from "../ui.js?v=176f461dd3fd";

let mode = null;
let users = null;
let query = "";

export async function renderLogin(main, _params, ctx) {
  if (!mode) mode = await get("/api/auth-mode");
  if (!mode.demo) return passwordForm(main, ctx);
  if (!users) users = await get("/api/demo-users");
  main.innerHTML = `<section class="login card">
    <div class="login-head"><span class="logo logo-lg">OMI</span>
      <div><h1>${esc(t("app.title"))}</h1><p class="muted">${esc(t("v3.login.demo"))}</p></div></div>
    <input type="search" id="q" class="input" placeholder="${esc(t("login.search"))}" value="${esc(query)}" aria-label="${esc(t("login.search"))}">
    <ul class="userlist" id="list"></ul></section>`;
  const list = main.querySelector("#list");
  const draw = () => {
    const q = query.trim().toLowerCase();
    const shown = users.filter((u) => !q || [u.full_name, t("v3.level." + u.perm_level), u.outlet_name, t("position." + u.position_code),
      u.job_title ? t("title." + u.job_title) : ""].join(" ").toLowerCase().includes(q)).slice(0, 80);
    let last = null;
    list.innerHTML = shown.map((u) => {
      const head = u.perm_level !== last ? `<li class="lv-h">${esc(t("v3.level." + u.perm_level))}</li>` : "";
      last = u.perm_level;
      return `${head}<li><button type="button" data-id="${u.id}">
      <span class="u-name">${esc(u.full_name)}</span>
      <span class="u-meta"><span class="role lv-${u.perm_level.toLowerCase()}">${esc(t("v3.level." + u.perm_level))}</span>
      ${esc(posLabel(u))} · ${esc(u.outlet_name)}</span></button></li>`;
    }).join("");
  };
  draw();
  main.querySelector("#q").addEventListener("input", (e) => { query = e.target.value; draw(); });
  list.addEventListener("click", async (e) => {
    const b = e.target.closest("button[data-id]");
    if (!b) return;
    b.disabled = true;
    try {
      const { token } = await post("/api/login", { user_id: Number(b.dataset.id) });
      await ctx.onLogin(token);
    } catch (err) {
      b.disabled = false;
      alert(errMsg(err));
    }
  });
}

function passwordForm(main, ctx) {
  main.innerHTML = `<section class="login card">
    <div class="login-head"><span class="logo logo-lg">OMI</span>
      <div><h1>${esc(t("app.title"))}</h1><p class="muted">${esc(t("v3.login.sub"))}</p></div></div>
    <form id="lf" class="login-form" novalidate>
      <label class="field"><span>${esc(t("v3.login.employee_no"))}</span>
        <input class="input" id="eno" autocomplete="username" autocapitalize="characters" required></label>
      <label class="field"><span>${esc(t("v3.login.password"))}</span>
        <input class="input" id="pw" type="password" autocomplete="current-password" required></label>
      <p class="form-err" id="lerr" role="alert" hidden></p>
      <div class="actions"><button class="btn btn-lg" type="submit">${esc(t("v3.login.sign_in"))}</button></div>
    </form></section>`;
  main.querySelector("#lf").onsubmit = async (e) => {
    e.preventDefault();
    const err = main.querySelector("#lerr");
    err.hidden = true;
    try {
      const { token } = await post("/api/login", { employee_no: main.querySelector("#eno").value, password: main.querySelector("#pw").value });
      await ctx.onLogin(token);
    } catch (x) {
      err.textContent = errMsg(x);
      err.hidden = false;
    }
  };
}
