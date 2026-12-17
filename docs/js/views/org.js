// Org Chart module UI: structure, people and responsibility coverage. Visible to everyone signed in.
import { t } from "../i18n.js?v=e42f8a568fa7";
import { get, onSessionChange } from "../api.js?v=e42f8a568fa7";
import { esc, posLabel } from "../ui.js?v=e42f8a568fa7";

const TABS = ["structure", "people", "coverage"];
const SLOTS = ["IN_CHARGE", "SECOND", "SUCCESSOR"];
let cache = null;
let query = "";
onSessionChange(() => { cache = null; query = ""; });

const who = (x) => x.employee_id
  ? `<a class="pchip" href="#/org/people/${x.employee_id}">${esc(x.name)}</a>`
  : `<span class="pchip role" title="${esc(t("org.role_note"))}">${esc(t("position." + x.position_code))}</span>`;
const unitName = (code) => t("department." + code);

export async function renderOrg(main, [tab, id], ctx) {
  if (!TABS.includes(tab)) { location.hash = "#/org/structure"; return; }
  cache = await get("/api/org/chart");
  const m = cache.meta;
  main.innerHTML = `
    <div class="page-head"><div><h1>${esc(t("org.title"))}</h1>
      <p class="muted">${esc(t("org.as_of", { date: m.as_of || "–", source: m.source || "–" }))}</p>
      <p class="muted small">${esc(t("org.demo_note"))}</p></div></div>
    <nav class="tabs" role="tablist">${TABS.map((x) => `<a role="tab" href="#/org/${x}" class="${x === tab ? "on" : ""}" aria-selected="${x === tab}">${esc(t("org.tab." + x))}</a>`).join("")}</nav>
    <div id="org"></div>`;
  const el = main.querySelector("#org");
  if (tab === "structure") structure(el);
  if (tab === "people") await people(el, id ? Number(id) : null);
  if (tab === "coverage") coverage(el);
}

function structure(el) {
  const units = cache.units;
  const kids = (id) => units.filter((u) => u.parent_id === id);
  const root = units.find((u) => u.kind === "COMPANY");
  const fnTable = (u, head) => u.functions.length ? `<table class="tbl fn-tbl"><thead><tr><th>${esc(t("org.function"))}</th>
      ${SLOTS.map((s) => `<th>${esc(t("org.slot." + s))}</th>`).join("")}</tr></thead><tbody>
      ${u.functions.map((f) => `<tr><td>${esc(t("orgfn." + f.code))}</td>${SLOTS.map((s) => `<td>${(f.slots[s] || []).map(who).join(" ")
        || (s === "IN_CHARGE" ? `<span class="muted small">${head ? esc(t("org.inherits", { name: head })) : esc(t("org.vacant"))}</span>` : "")}</td>`).join("")}</tr>`).join("")}
      </tbody></table>` : "";
  const unitCard = (u, parentHead) => {
    const head = u.head_name || parentHead;
    const subs = kids(u.id);
    return `<section class="card ounit tone-b-${esc(u.tone || "navy")}" id="u-${u.code}">
      <header class="ounit-h"><div><small class="muted">${esc(t("org.kind." + u.kind))}</small>
        <h2>${esc(unitName(u.code))}</h2></div>
        <div class="ounit-meta">${u.head_name ? `<span class="muted small">${esc(t("org.head"))}</span> ${who({ employee_id: u.head_employee_id, name: u.head_name })}
          ${u.head_title ? `<span class="chip tone-g3">${esc(u.head_title)}</span>` : ""}` : ""}
          <span class="muted small">${esc(t("org.members", { n: u.members }))}</span></div></header>
      ${fnTable(u, head)}
      ${u.code === "RETAIL_OPS" ? outlets() : ""}
      ${subs.map((s) => `<div class="osub">${unitCard(s, head)}</div>`).join("")}
    </section>`;
  };
  el.innerHTML = `
    <div class="ceo-card"><small>${esc(unitName(root.code))}</small>
      <b>${who({ employee_id: root.head_employee_id, name: root.head_name })}</b><span>CEO</span></div>
    <nav class="unit-jump">${kids(root.id).map((u) => `<a href="#/org/structure" data-jump="u-${u.code}" class="tone-b-${esc(u.tone || "navy")}">
      ${esc(unitName(u.code))}<small>${esc(u.head_name || "")}${u.head_title ? " · " + esc(u.head_title) : ""}</small></a>`).join("")}</nav>
    ${kids(root.id).map((u) => unitCard(u, root.head_name)).join("")}
    <p class="note">${esc(t("org.role_note"))}</p>`;
  el.querySelectorAll("[data-jump]").forEach((a) => a.onclick = (e) => {
    e.preventDefault(); document.getElementById(a.dataset.jump).scrollIntoView({ behavior: "smooth", block: "start" });
  });
}

function outlets() {
  return `<h3>${esc(t("org.outlets"))}</h3><div class="outlet-grid">${cache.outlets.filter((o) => !o.is_hq).map((o) =>
    `<div class="outlet"><b>${esc(o.name)}</b><span class="muted small">${esc(t("org.outlet_oic"))}: ${o.oic ? who({ employee_id: o.oic.id, name: o.oic.full_name }) : "–"}</span>
     <span class="muted small">${esc(t("org.members", { n: o.headcount }))}</span></div>`).join("")}</div>`;
}

async function people(el, id) {
  const match = (p) => {
    if (!query) return true;
    const q = query.toLowerCase();
    return [p.full_name, unitName(p.department_code), t("position." + p.position_code), p.outlet_name].some((s) => (s || "").toLowerCase().includes(q));
  };
  el.innerHTML = `<div class="people-wrap">
    <section class="card"><input type="search" id="oq" class="input" placeholder="${esc(t("org.search"))}" value="${esc(query)}">
      <ul class="plist" id="plist"></ul></section>
    <section class="card" id="pcard">${id ? `<p class="muted">${esc(t("common.loading"))}</p>` : `<p class="muted">${esc(t("org.search"))}</p>`}</section></div>`;
  const list = el.querySelector("#plist");
  const draw = () => {
    list.innerHTML = cache.people.filter(match).map((p) => `<li class="${p.id === id ? "on" : ""}"><a href="#/org/people/${p.id}">
      <b>${esc(p.full_name)}</b><span class="muted small">${esc(posLabel(p))} · ${esc(unitName(p.department_code))}${p.department_code === "RETAIL_OPS" ? " · " + esc(p.outlet_name) : ""}</span>
      ${p.responsibilities ? `<span class="count">${p.responsibilities}</span>` : ""}</a></li>`).join("") || `<li class="muted">${esc(t("org.none"))}</li>`;
  };
  draw();
  const q = el.querySelector("#oq");
  q.oninput = () => { query = q.value; draw(); };
  if (!id) return;
  const p = await get("/api/org/people/" + id);
  const slotName = (s) => t("org.slot." + s);
  el.querySelector("#pcard").innerHTML = `
    <h2>${esc(p.full_name)}</h2>
    <p class="meta-line">${esc(posLabel(p))} · ${p.unit_path.filter((c) => c !== "OMI_GROUP").map(unitName).map(esc).join(" › ")} · ${esc(p.outlet_name)}</p>
    ${p.can_open_profile ? `<a class="btn btn-sm" href="#/employee/${p.id}">${esc(t("org.open_profile"))}</a>` : ""}
    <dl class="dl">
      <dt>${esc(t("org.chain"))}</dt><dd>${p.chain.length ? p.chain.map((c) => who({ employee_id: c.id, name: c.full_name })).join(" › ") : "–"}
        ${p.derived_line ? `<br><small class="warn-text">${esc(t("org.derived"))}</small>` : ""}</dd>
      <dt>${esc(t("org.direct_reports"))}</dt><dd>${p.direct_reports.map((c) => who({ employee_id: c.id, name: c.full_name })).join(" ") || "–"}</dd>
      <dt>${esc(t("org.downline"))}</dt><dd>${esc(t("org.members", { n: p.downline }))}</dd>
      ${p.heads.length ? `<dt>${esc(t("org.heads"))}</dt><dd>${p.heads.map((c) => `<span class="tag">${esc(unitName(c))}</span>`).join(" ")}</dd>` : ""}
    </dl>
    <h3>${esc(t("org.responsibilities"))}</h3>
    ${p.responsibilities.length ? `<table class="tbl"><tbody>${p.responsibilities.map((r) => `<tr><td>${esc(t("orgfn." + r.function_code))}
      <small class="sub">${esc(unitName(r.unit_code))}</small></td><td><span class="chip slot-${r.slot}">${esc(slotName(r.slot))}</span></td></tr>`).join("")}</tbody></table>`
      : `<p class="muted">${esc(t("org.none"))}</p>`}`;
}

function coverage(el) {
  const c = cache.coverage;
  const pct = (n) => Math.round((100 * n) / c.functions);
  const fns = cache.units.flatMap((u) => u.functions.map((f) => ({ ...f, unit: u })));
  const unassigned = fns.filter((f) => !Object.keys(f.slots).length);
  const single = fns.filter((f) => f.slots.IN_CHARGE && !f.slots.SECOND);
  const load = cache.people.filter((p) => p.responsibilities).sort((a, b) => b.responsibilities - a.responsibilities);
  const max = Math.max(1, ...load.map((p) => p.responsibilities));
  const fnList = (list) => `<ul class="fn-list">${list.map((f) => `<li>${esc(t("orgfn." + f.code))} <small class="muted">${esc(unitName(f.unit.code))}</small>
    ${(f.slots.IN_CHARGE || []).map(who).join(" ")}</li>`).join("")}</ul>`;
  el.innerHTML = `
    <div class="kpis">
      <div class="kpi"><span>${esc(t("org.cov.functions"))}</span><b>${c.functions}</b></div>
      <div class="kpi"><span>${esc(t("org.cov.in_charge"))}</span><b>${c.in_charge}</b><small>${pct(c.in_charge)}%</small></div>
      <div class="kpi"><span>${esc(t("org.cov.second"))}</span><b>${c.second}</b><small>${pct(c.second)}%</small></div>
      <div class="kpi"><span>${esc(t("org.cov.successor"))}</span><b>${c.successor}</b><small>${pct(c.successor)}%</small></div>
      <div class="kpi kpi-warn"><span>${esc(t("org.cov.single"))}</span><b>${c.single_point}</b><small>${esc(t("org.cov.single_sub"))}</small></div></div>
    <div class="grid2 grid-wide">
      <section class="card"><h2>${esc(t("org.cov.load"))}</h2><p class="muted small">${esc(t("org.cov.load_sub"))}</p>
        <ul class="rank">${load.map((p) => `<li><span class="rank-l"><a href="#/org/people/${p.id}">${esc(p.full_name)}</a></span>
          <span class="rank-t"><i style="width:${(p.responsibilities / max) * 100}%"></i></span><span class="rank-v">${p.responsibilities}</span></li>`).join("")}</ul></section>
      <section class="card"><h2>${esc(t("org.cov.single"))}</h2><p class="muted small">${esc(t("org.cov.single_sub"))}</p>${fnList(single)}</section>
    </div>
    <section class="card"><h2>${esc(t("org.cov.unassigned"))} (${unassigned.length})</h2>${fnList(unassigned)}</section>`;
}

/** Profile panel: where this person sits in the organisation (from the Org Chart module). */
export function orgPanel(o) {
  if (!o) return "";
  return `<section class="card"><h2>${esc(t("profile.org"))}</h2>
    <dl class="dl"><dt>${esc(t("org.chain"))}</dt><dd>${o.chain.map((c) => `<a href="#/org/people/${c.id}">${esc(c.full_name)}</a>`).join(" › ") || "–"}</dd>
      <dt>${esc(t("org.direct_reports"))}</dt><dd>${o.direct_reports.length}</dd>
      ${o.heads.length ? `<dt>${esc(t("org.heads"))}</dt><dd>${o.heads.map((c) => `<span class="tag">${esc(unitName(c))}</span>`).join(" ")}</dd>` : ""}
      ${o.responsibilities.length ? `<dt>${esc(t("org.responsibilities"))}</dt><dd>${o.responsibilities.map((r) =>
        `<span class="tag">${esc(t("orgfn." + r.function_code))} · ${esc(t("org.slot." + r.slot))}</span>`).join(" ")}</dd>` : ""}</dl>
    <a class="btn btn-sm btn-ghost" href="#/org/people/${o.id}">${esc(t("nav.org"))} →</a></section>`;
}
