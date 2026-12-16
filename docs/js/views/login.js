// DEMO sign-in: pick a seeded account. Production replaces this with company SSO.
import { t } from "../i18n.js?v=9c8f8f932e26";
import { get, post } from "../api.js?v=9c8f8f932e26";
import { esc, errMsg, posLabel, roleLabel } from "../ui.js?v=9c8f8f932e26";

let users = null;
let query = "";

export async function renderLogin(main, _params, ctx) {
  if (!users) users = await get("/api/demo-users");
  main.innerHTML = `<section class="login card">
    <div class="login-head"><span class="logo logo-lg">OMI</span>
      <div><h1>${esc(t("app.title"))}</h1><p class="muted">${esc(t("login.subtitle"))}</p></div></div>
    <input type="search" id="q" class="input" placeholder="${esc(t("login.search"))}" value="${esc(query)}" aria-label="${esc(t("login.search"))}">
    <ul class="userlist" id="list"></ul></section>`;
  const list = main.querySelector("#list");
  const draw = () => {
    const q = query.trim().toLowerCase();
    const shown = users.filter((u) => !q || [u.full_name, t("role." + u.role), u.role, u.outlet_name, t("position." + u.position_code), u.job_title ? t("title." + u.job_title) : ""]
      .join(" ").toLowerCase().includes(q)).slice(0, 60);
    list.innerHTML = shown.map((u) => `<li><button type="button" data-id="${u.id}">
      <span class="u-name">${esc(u.full_name)}</span>
      <span class="u-meta"><span class="role role-${u.role.toLowerCase()}">${esc(roleLabel(u))}</span>
      ${esc(posLabel(u))} · ${esc(u.outlet_name)}</span></button></li>`).join("");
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
