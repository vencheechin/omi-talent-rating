// Admin Portal (V3.0 section 3). Each page calls /api/admin/*, where the server checks the capability
// and the caller's scope again; these pages never decide access on their own.
import { t } from "../i18n.js?v=02c589f05d4f";
import { get, post, put, del, onSessionChange } from "../api.js?v=02c589f05d4f";
import { esc, fmt, boxChip, options, toast, errMsg, posLabel, levelChip, levelOf, bandChip, compLabel, BOX_ORDER, nineBoxGrid, cycleLabel } from "../ui.js?v=02c589f05d4f";
import { progressChip } from "./my.js?v=02c589f05d4f";
import { evidenceLine } from "./assessments.js?v=02c589f05d4f";

const F = {};                       // shared filters: cycle_id, outlet_id, department_id, country_code, position_code, reviewer_type
let empQuery = { q: "", status: "ACTIVE" };
let editing = null;
onSessionChange(() => { for (const k of Object.keys(F)) delete F[k]; editing = null; });

const qs = (extra = {}) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(Object.assign({}, F, extra))) if (v !== "" && v != null) p.set(k, v);
  const s = p.toString();
  return s ? "?" + s : "";
};
const cyc = (r) => `${r.year} ${t("period." + r.period)}`;
const yes = (v) => (v ? "✓" : "–");

const PAGES = {
  overview, employees, cycles, development, ninebox, calibrate, "360": threeSixty, culture, reports,
  questions, scoring, users, audit,
};

export async function renderAdmin(main, [page, id], ctx) {
  const fn = PAGES[page || "overview"];
  if (!fn) { location.hash = "#/admin"; return; }
  await fn(main, id ? Number(id) : null, ctx);
}

function head(title, sub, right = "") {
  return `<div class="page-head"><div><h1>${esc(title)}</h1>${sub ? `<p class="muted">${esc(sub)}</p>` : ""}</div>${right ? `<div class="head-r">${right}</div>` : ""}</div>`;
}

function filterBar(ctx, show = ["cycle", "outlet", "department", "country", "position"]) {
  const m = ctx.meta;
  if (!F.cycle_id) F.cycle_id = m.latest_cycle_id;
  const years = [...new Set(m.cycles.map((c) => c.year))];
  const yearSel = F.year || "";
  const cycles = m.cycles.filter((c) => !yearSel || String(c.year) === String(yearSel));
  const sel = (k, label, list, cur, labFn) => `<label>${esc(label)}<select class="input" data-f="${k}">${options(list, cur, labFn)}</select></label>`;
  const parts = [];
  if (show.includes("cycle")) {
    parts.push(sel("year", t("common.year"), years, yearSel, (y) => y));
    parts.push(`<label>${esc(t("common.cycle"))}<select class="input" data-f="cycle_id">${options(cycles.map((c) => ({ value: c.id,
      label: `${cyc(c)}${c.status === "OPEN" ? " · " + t("v3.cycle.OPEN") : ""}` })), F.cycle_id, null, { placeholder: false })}</select></label>`);
  }
  if (show.includes("outlet")) parts.push(sel("outlet_id", t("common.outlet"), m.outlets.map((o) => ({ value: o.id, label: o.name })), F.outlet_id));
  if (show.includes("department")) parts.push(sel("department_id", t("common.department"), m.departments.map((d) => ({ value: d.id, label: t("department." + d.code) })), F.department_id));
  if (show.includes("country")) parts.push(sel("country_code", t("common.country"), m.countries, F.country_code, (c) => t("country." + c)));
  if (show.includes("position")) parts.push(sel("position_code", t("common.position"), m.positions.map((p) => p.code), F.position_code, (c) => t("position." + c)));
  if (show.includes("reviewer")) parts.push(sel("reviewer_type", t("common.reviewer_type"), m.reviewer_types, F.reviewer_type, (c) => t("reviewer." + c)));
  return `<div class="filters adm-filters">${parts.join("")}</div>`;
}

function bindFilters(main, redraw) {
  main.querySelectorAll("[data-f]").forEach((s) => s.onchange = () => {
    F[s.dataset.f] = s.value;
    if (s.dataset.f === "year") F.cycle_id = "";
    redraw();
  });
}

// ================================================================ 3.1 dashboard
async function overview(main, _id, ctx) {
  if (!F.cycle_id) F.cycle_id = ctx.meta.latest_cycle_id;
  const d = await get("/api/admin/overview" + qs());
  const nbN = Object.values(d.nine_box).reduce((a, b) => a + b, 0);
  const culture = Object.entries(d.culture).filter(([, v]) => v != null);
  const cAvg = culture.length ? culture.reduce((a, [, v]) => a + v, 0) / culture.length : null;
  main.innerHTML = head(t("v3.a.overview"), t("v3.ov.sub")) + filterBar(ctx, ["cycle", "outlet", "department", "country", "position", "reviewer"]) + `
    <p class="meta-line">${esc(cyc(d.cycle))} · ${esc(t("v3.cycle." + d.cycle.status))} · ${esc(t(d.cycle.results_released ? "v3.cycle.released" : "v3.cycle.not_released"))}</p>
    <div class="kpis">
      <div class="kpi"><span>${esc(t("v3.ov.total"))}</span><b>${d.total_employees}</b></div>
      <div class="kpi"><span>${esc(t("v3.ov.completed"))}</span><b>${d.assignments.completed}</b><small>${esc(t("v3.ov.of", { n: d.assignments.total }))}</small></div>
      <div class="kpi${d.assignments.pending ? " kpi-warn" : ""}"><span>${esc(t("v3.ov.pending"))}</span><b>${d.assignments.pending}</b></div>
      <div class="kpi${d.awaiting_calibration ? " kpi-warn" : ""}"><span>${esc(t("v3.ov.awaiting"))}</span><b>${d.awaiting_calibration}</b>
        <small>${esc(t("v3.ov.calibrated", { n: d.calibrated }))}</small></div>
      <div class="kpi"><span>${esc(t("v3.ov.completeness"))}</span><b>${d.completeness.assignments_pct ?? "–"}%</b>
        <small>${esc(t("v3.ov.answers_rated", { pct: d.completeness.answers_rated_pct ?? "–" }))}</small></div>
    </div>
    <div class="grid2">
      <section class="card"><h2>${esc(t("v3.ov.averages"))} <small class="muted">${esc(t("v3.ov.n_results", { n: d.results }))}</small></h2>
        <div class="tiles">${["mindset", "passion", "ability"].map((k) => `<div class="tile"><span class="tile-k">${esc(t("talent." + k))}</span>
          <span class="tile-v">${fmt(d.averages[k])}</span>${bandChip(d.averages[k])}</div>`).join("")}</div>
        <h3>${esc(t("v3.ov.culture"))}: ${fmt(cAvg)}</h3>
        <ul class="bars">${culture.map(([k, v]) => `<li><span class="bars-l">${esc(t("dim." + k))}</span><span class="bars-t">
          <span class="bars-f lvl-bg-${(levelOf(v) || "none").toLowerCase()}" style="width:${(v / 5) * 100}%"></span></span><span class="bars-v">${fmt(v)}</span></li>`).join("")}</ul>
        ${d.culture_n < 3 ? `<p class="muted">${esc(t("v3.insufficient"))}</p>` : ""}
      </section>
      <section class="card"><h2>${esc(t("v3.ov.ninebox"))} <small class="muted">${esc(t("v3.box.system"))}</small></h2>
        ${nineBoxGrid(null, d.nine_box)}
        <p class="muted small">${esc(t("v3.ov.nb_note", { n: nbN, cal: Object.values(d.nine_box_final).reduce((a, b) => a + b, 0) }))}</p>
        <p><a href="#/admin/ninebox">${esc(t("v3.a.ninebox"))} →</a></p></section>
    </div>`;
  bindFilters(main, () => overview(main, _id, ctx));
}

// ================================================================ 3.2 employees
async function employees(main, id, ctx) {
  const m = ctx.meta;
  const list = await get("/api/admin/employees" + qs({ cycle_id: "", year: "", q: empQuery.q, status: empQuery.status, reviewer_type: "" }));
  const canEdit = ctx.can("MANAGE_EMPLOYEES");
  const hist = id ? await get(`/api/admin/employees/${id}/history`) : null;
  const e = editing === "new" ? {} : list.find((x) => x.id === editing);
  main.innerHTML = head(t("v3.a.employees"), t("v3.emp.sub"), canEdit ? `<button class="btn" id="add">${esc(t("v3.emp.add"))}</button>
      <button class="btn-ghost" id="imp">${esc(t("v3.emp.import"))}</button>` : "")
    + filterBar(ctx, ["outlet", "department", "country", "position"]) + `
    <div class="filters"><label>${esc(t("v3.search"))}<input class="input" id="eq" value="${esc(empQuery.q)}"></label>
      <label>${esc(t("v3.emp.status"))}<select class="input" id="est">${options(["ACTIVE", "INACTIVE"], empQuery.status, (c) => t("v3.status." + c), { placeholder: true })}</select></label></div>
    ${editing ? empForm(e || {}, m, list) : ""}
    <div id="impbox"></div>
    ${hist ? `<section class="card"><h2>${esc(t("v3.emp.history"))} · ${esc((list.find((x) => x.id === id) || {}).full_name || "")}</h2>
      ${hist.length ? `<table class="tbl"><thead><tr><th>${esc(t("v3.when"))}</th><th>${esc(t("v3.emp.field"))}</th><th>${esc(t("v3.emp.old"))}</th>
        <th>${esc(t("v3.emp.new"))}</th><th>${esc(t("v3.by"))}</th><th>${esc(t("v3.reason"))}</th></tr></thead><tbody>
        ${hist.map((h) => `<tr><td class="nowrap">${esc(h.at.replace("T", " ").slice(0, 16))}</td><td>${esc(h.field)}</td><td>${esc(h.old_value ?? "")}</td>
          <td>${esc(h.new_value ?? "")}</td><td>${esc(h.by_name || "")}</td><td>${esc(h.reason || "")}</td></tr>`).join("")}</tbody></table>` : `<p class="muted">${esc(t("common.none"))}</p>`}</section>` : ""}
    <section class="card"><p class="muted small">${esc(t("v3.emp.count", { n: list.length }))}</p><div class="tscroll"><table class="tbl">
      <thead><tr><th>${esc(t("v3.emp.no"))}</th><th>${esc(t("common.employee_name"))}</th><th>${esc(t("common.position"))}</th><th>${esc(t("common.outlet"))}</th>
        <th>${esc(t("common.department"))}</th><th>${esc(t("common.manager"))}</th><th>${esc(t("v3.level"))}</th><th>${esc(t("v3.emp.status"))}</th><th></th></tr></thead><tbody>
      ${list.map((x) => `<tr><td>${esc(x.employee_no)}</td><td><a href="#/employee/${x.id}">${esc(x.full_name)}</a></td><td>${esc(posLabel(x))}</td>
        <td>${esc(x.outlet_name)}</td><td>${esc(t("department." + x.department_code))}</td><td>${esc(x.manager_name || "–")}</td>
        <td>${x.perm_level ? esc(t("v3.level." + x.perm_level)) : "–"}</td><td>${esc(t("v3.status." + x.status))}</td>
        <td class="nowrap">${canEdit ? `<button class="btn-link" data-edit="${x.id}">${esc(t("v3.edit"))}</button> ` : ""}
          <a href="#/admin/employees/${x.id}">${esc(t("v3.emp.history"))}</a></td></tr>`).join("")}</tbody></table></div></section>`;
  const redraw = () => employees(main, id, ctx);
  bindFilters(main, redraw);
  main.querySelector("#eq").onchange = (ev) => { empQuery.q = ev.target.value; redraw(); };
  main.querySelector("#est").onchange = (ev) => { empQuery.status = ev.target.value; redraw(); };
  const add = main.querySelector("#add");
  if (add) add.onclick = () => { editing = "new"; redraw(); };
  main.querySelectorAll("[data-edit]").forEach((b) => b.onclick = () => { editing = Number(b.dataset.edit); redraw(); window.scrollTo(0, 0); });
  const imp = main.querySelector("#imp");
  if (imp) imp.onclick = () => {
    main.querySelector("#impbox").innerHTML = `<section class="card"><h2>${esc(t("v3.emp.import"))}</h2>
      <p class="muted small">${esc(t("v3.emp.import_cols"))}</p><code class="code">employee_no,full_name,outlet_code,department_code,position_code,manager_employee_no,hire_date,status</code>
      <textarea id="csv" class="input" rows="6"></textarea><input type="file" id="csvf" accept=".csv,text/csv">
      <div class="actions"><button class="btn" id="doimp">${esc(t("v3.emp.import"))}</button></div></section>`;
    main.querySelector("#csvf").onchange = async (ev) => { const f = ev.target.files[0]; if (f) main.querySelector("#csv").value = await f.text(); };
    main.querySelector("#doimp").onclick = async () => {
      try {
        const r = await post("/api/admin/employees/import", { csv: main.querySelector("#csv").value });
        toast(t("v3.emp.imported", r)); redraw();
      } catch (x) {
        const lines = x.body && x.body.errors && x.body.errors.lines;
        toast(lines ? t("v3.emp.import_err", { line: lines[0].line, field: lines[0].error }) : errMsg(x), "err");
      }
    };
  };
  const f = main.querySelector("#empf");
  if (f) {
    f.querySelector("#cancel").onclick = () => { editing = null; redraw(); };
    f.onsubmit = async (ev) => {
      ev.preventDefault();
      const val = (k) => f.querySelector(`[name=${k}]`).value;
      const data = {};
      for (const k of ["full_name", "outlet_id", "department_id", "position_code", "job_title", "manager_id", "hire_date", "status"]) {
        const el = f.querySelector(`[name=${k}]`); if (el) data[k] = el.value;
      }
      data.reason = val("reason");
      try {
        if (editing === "new") { data.employee_no = val("employee_no"); await post("/api/admin/employees", data); }
        else await put("/api/admin/employees/" + editing, data);
        editing = null; toast(t("v3.saved")); redraw();
      } catch (x) {
        const errs = (x.body && x.body.errors) || {};
        toast(Object.keys(errs).length ? t("v3.emp.err", { fields: Object.keys(errs).map((k) => `${k}: ${errs[k]}`).join(", ") }) : errMsg(x), "err");
      }
    };
  }
}

function empForm(e, m, list) {
  const isNew = !e.id;
  return `<section class="card"><h2>${esc(t(isNew ? "v3.emp.add" : "v3.emp.edit"))}${e.full_name ? " · " + esc(e.full_name) : ""}</h2>
    <form id="empf" class="fgrid" novalidate>
      ${isNew ? `<label class="field"><span>${esc(t("v3.emp.no"))} *</span><input class="input" name="employee_no" required></label>` : ""}
      <label class="field"><span>${esc(t("common.employee_name"))} *</span><input class="input" name="full_name" value="${esc(e.full_name || "")}" required></label>
      <label class="field"><span>${esc(t("common.outlet"))} *</span><select class="input" name="outlet_id">${options(m.outlets.map((o) => ({ value: o.id, label: o.name })), e.outlet_id)}</select></label>
      <label class="field"><span>${esc(t("common.department"))} *</span><select class="input" name="department_id">${options(m.departments.map((d) => ({ value: d.id, label: t("department." + d.code) })), e.department_id)}</select></label>
      <label class="field"><span>${esc(t("common.position"))} *</span><select class="input" name="position_code">${options(m.positions.map((p) => p.code), e.position_code, (c) => t("position." + c))}</select></label>
      <label class="field"><span>${esc(t("v3.emp.title"))}</span><select class="input" name="job_title">${options(["CEO", "COO", "CMO"], e.job_title, (c) => t("title." + c))}</select></label>
      <label class="field"><span>${esc(t("common.manager"))}</span><select class="input" name="manager_id">${options(list.filter((x) => x.id !== e.id && x.status === "ACTIVE")
        .map((x) => ({ value: x.id, label: `${x.full_name} (${x.employee_no})` })), e.manager_id)}</select></label>
      <label class="field"><span>${esc(t("common.hire_date"))}</span><input class="input" type="date" name="hire_date" value="${esc(e.hire_date || "")}"></label>
      ${isNew ? "" : `<label class="field"><span>${esc(t("v3.emp.status"))}</span><select class="input" name="status">${options(["ACTIVE", "INACTIVE"], e.status, (c) => t("v3.status." + c), { placeholder: false })}</select></label>`}
      <label class="field span2"><span>${esc(t("v3.reason"))}</span><input class="input" name="reason" maxlength="200"></label>
      <div class="actions span2"><button class="btn" type="submit">${esc(t("v3.save"))}</button><button type="button" class="btn-ghost" id="cancel">${esc(t("v3.cancel"))}</button>
        <small class="muted">${esc(t("v3.emp.history_kept"))}</small></div>
    </form></section>`;
}

// ================================================================ 3.3 cycles + assignments
async function cycles(main, id, ctx) {
  const list = await get("/api/admin/cycles");
  const canM = ctx.can("MANAGE_ASSESSMENTS");
  const c = id ? list.find((x) => x.id === id) : null;
  let asg = null;
  if (c) asg = await get(`/api/admin/cycles/${id}/assignments` + qs({ cycle_id: "", year: "", q: F.aq || "", status: F.astatus || "" }));
  main.innerHTML = head(t("v3.a.cycles"), t("v3.cyc.sub")) + (canM && !c ? `<section class="card"><h2>${esc(t("v3.cyc.new"))}</h2>
      <form id="cf" class="filters">
        <label>${esc(t("common.year"))}<input class="input" name="year" type="number" min="2024" max="2100" value="${new Date().getFullYear()}"></label>
        <label>${esc(t("common.period"))}<select class="input" name="period">${options(ctx.meta.periods, "", (p) => t("period." + p))}</select></label>
        <label>${esc(t("v3.cyc.start"))}<input class="input" name="start_date" type="date"></label>
        <label>${esc(t("v3.cyc.end"))}<input class="input" name="end_date" type="date"></label>
        <button class="btn" type="submit">${esc(t("v3.cyc.create"))}</button></form></section>` : "")
    + (c ? cycleDetail(c, asg, canM, ctx) : `<section class="card"><div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("common.cycle"))}</th>
      <th>${esc(t("v3.cyc.dates"))}</th><th>${esc(t("v3.emp.status"))}</th><th>${esc(t("v3.cyc.release"))}</th><th class="num">${esc(t("v3.cyc.assigned"))}</th>
      <th class="num">${esc(t("v3.ov.completed"))}</th><th class="num">${esc(t("v3.ov.pending"))}</th><th></th></tr></thead><tbody>
      ${list.map((x) => `<tr><td><b>${esc(cyc(x))}</b></td><td class="nowrap">${esc(x.start_date)} – ${esc(x.end_date)}</td>
        <td>${esc(t("v3.cycle." + x.status))}</td><td>${esc(t(x.results_released ? "v3.cycle.released" : "v3.cycle.not_released"))}</td>
        <td class="num">${x.assigned}</td><td class="num">${x.completed || 0}</td><td class="num">${x.pending || 0}</td>
        <td><a href="#/admin/cycles/${x.id}">${esc(t("v3.cyc.manage"))} →</a></td></tr>`).join("")}</tbody></table></div></section>`);
  const cf = main.querySelector("#cf");
  if (cf) cf.onsubmit = async (e) => {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(cf));
    try { const r = await post("/api/admin/cycles", d); await ctx.refreshMeta(); toast(t("v3.saved")); location.hash = "#/admin/cycles/" + r.id; }
    catch (x) { toast(errMsg(x), "err"); }
  };
  if (!c) return;
  const redraw = () => cycles(main, id, ctx);
  const act = async (fn) => { try { await fn(); await ctx.refreshMeta(); toast(t("v3.saved")); redraw(); } catch (x) { toast(errMsg(x), "err"); } };
  const on = (sel, fn) => { const el = main.querySelector(sel); if (el) el.onclick = fn; };
  on("#gen", () => act(() => post(`/api/admin/cycles/${id}/generate`, { peers: true })));
  on("#remindall", () => act(() => post(`/api/admin/cycles/${id}/remind`)));
  on("#close", () => confirm(t("v3.cyc.close_confirm")) && act(() => put("/api/admin/cycles/" + id, { status: "CLOSED" })));
  on("#reopencyc", () => act(() => put("/api/admin/cycles/" + id, { status: "OPEN" })));
  on("#release", () => act(() => put("/api/admin/cycles/" + id, { results_released: !c.results_released })));
  const dates = main.querySelector("#dates");
  if (dates) dates.onsubmit = (e) => { e.preventDefault(); act(() => put("/api/admin/cycles/" + id, Object.fromEntries(new FormData(dates)))); };
  main.querySelector("#aq").onchange = (e) => { F.aq = e.target.value; redraw(); };
  main.querySelector("#ast").onchange = (e) => { F.astatus = e.target.value; redraw(); };
  main.querySelectorAll("[data-remind]").forEach((b) => b.onclick = () => act(() => post(`/api/admin/assignments/${b.dataset.remind}/remind`)));
  main.querySelectorAll("[data-del]").forEach((b) => b.onclick = () => confirm(t("v3.cyc.del_confirm")) && act(() => del("/api/admin/assignments/" + b.dataset.del)));
  main.querySelectorAll("[data-reopen]").forEach((b) => b.onclick = () => {
    const reason = prompt(t("v3.cyc.reopen_reason"));
    if (reason && reason.trim()) act(() => post(`/api/admin/assignments/${b.dataset.reopen}/reopen`, { reason }));
  });
  const af = main.querySelector("#af");
  if (af) {
    const emps = await get("/api/admin/employees?status=ACTIVE");
    const o = emps.map((x) => ({ value: x.id, label: `${x.full_name} (${x.employee_no})` }));
    af.querySelector("[name=employee_id]").innerHTML = options(o, "");
    af.querySelector("[name=reviewer_employee_id]").innerHTML = options(o, "");
    af.onsubmit = (e) => {
      e.preventDefault();
      const d = Object.fromEntries(new FormData(af));
      act(() => post(`/api/admin/cycles/${id}/assignments`, { employee_id: Number(d.employee_id), reviewer_employee_id: Number(d.reviewer_employee_id), reviewer_type: d.reviewer_type }));
    };
  }
}

function cycleDetail(c, asg, canM, ctx) {
  const open = c.status === "OPEN";
  return `<p><a href="#/admin/cycles">← ${esc(t("v3.a.cycles"))}</a></p>
    <section class="card"><h2>${esc(cyc(c))} · ${esc(t("v3.cycle." + c.status))} · ${esc(t(c.results_released ? "v3.cycle.released" : "v3.cycle.not_released"))}</h2>
      <p class="muted">${esc(t("v3.cyc.counts", { a: c.assigned, d: c.completed || 0, p: c.pending || 0 }))}</p>
      ${canM ? `<form id="dates" class="filters"><label>${esc(t("v3.cyc.start"))}<input class="input" name="start_date" type="date" value="${esc(c.start_date)}"></label>
        <label>${esc(t("v3.cyc.end"))}<input class="input" name="end_date" type="date" value="${esc(c.end_date)}"></label>
        <button class="btn-ghost" type="submit">${esc(t("v3.save"))}</button></form>
      <div class="actions">${open ? `<button class="btn" id="gen">${esc(t("v3.cyc.generate"))}</button>
        <button class="btn-ghost" id="remindall">${esc(t("v3.cyc.remind_all"))}</button>
        <button class="btn-ghost" id="close">${esc(t("v3.cyc.close"))}</button>` : `<button class="btn-ghost" id="reopencyc">${esc(t("v3.cyc.reopen_cycle"))}</button>`}
        <button class="btn-ghost" id="release">${esc(t(c.results_released ? "v3.cyc.unrelease" : "v3.cyc.release_btn"))}</button></div>
      <p class="muted small">${esc(t("v3.cyc.remind_note"))}</p>` : ""}</section>
    ${canM && open ? `<section class="card"><h2>${esc(t("v3.cyc.assign"))}</h2><form id="af" class="filters">
      <label>${esc(t("v3.cyc.subject"))}<select class="input" name="employee_id" required></select></label>
      <label>${esc(t("v3.cyc.reviewer"))}<select class="input" name="reviewer_employee_id" required></select></label>
      <label>${esc(t("common.reviewer_type"))}<select class="input" name="reviewer_type" required>${options(ctx.meta.reviewer_types, "", (r) => t("reviewer." + r))}</select></label>
      <button class="btn" type="submit">${esc(t("v3.cyc.assign_btn"))}</button></form></section>` : ""}
    <section class="card"><h2>${esc(t("v3.cyc.monitor"))}</h2>
      <div class="filters"><label>${esc(t("v3.search"))}<input class="input" id="aq" value="${esc(F.aq || "")}"></label>
        <label>${esc(t("v3.emp.status"))}<select class="input" id="ast">${options(["PENDING", "COMPLETED"], F.astatus || "", (s) => t("v3.astatus." + s))}</select></label></div>
      <div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("v3.cyc.subject"))}</th><th>${esc(t("common.reviewer_type"))}</th><th>${esc(t("v3.cyc.reviewer"))}</th>
        <th>${esc(t("v3.emp.status"))}</th><th></th></tr></thead><tbody>
        ${asg.map((a) => `<tr><td>${esc(a.employee_name)}<span class="sub">${esc(a.employee_no)} · ${esc(a.outlet_name)}</span></td>
          <td>${esc(t("reviewer." + a.reviewer_type))}</td><td>${esc(a.reviewer_name)}</td>
          <td>${esc(t("v3.astatus." + a.status))}${a.has_draft ? ` <small class="muted">${esc(t("v3.cyc.draft"))}</small>` : ""}
            ${a.reminded_at ? `<span class="sub">${esc(t("v3.cyc.reminded", { at: a.reminded_at.slice(0, 10) }))}</span>` : ""}
            ${a.reopen_reason ? `<span class="sub warn-text">${esc(t("v3.task.reopened", { reason: a.reopen_reason }))}</span>` : ""}</td>
          <td class="nowrap">${a.assessment_id ? `<a href="#/assessment/${a.assessment_id}">${esc(t("v3.tasks.view"))}</a> ` : ""}
            ${canM && open && a.status === "PENDING" ? `<button class="btn-link" data-remind="${a.id}">${esc(t("v3.cyc.remind"))}</button>
              ${a.assessment_id ? "" : `<button class="btn-link" data-del="${a.id}">${esc(t("v3.remove"))}</button>`}` : ""}
            ${canM && open && a.status === "COMPLETED" ? `<button class="btn-link" data-reopen="${a.id}">${esc(t("v3.cyc.reopen"))}</button>` : ""}</td></tr>`).join("")}
      </tbody></table></div></section>`;
}

// ================================================================ 3.9 development
async function development(main, _id, ctx) {
  const list = await get("/api/admin/development" + qs({ outlet_id: "", department_id: "", country_code: "", position_code: "", year: "", reviewer_type: "",
    approval: F.dapproval || "", progress: F.dprogress || "", cycle_id: F.dcycle || "" }));
  const canM = ctx.can("MANAGE_ASSESSMENTS");
  main.innerHTML = head(t("v3.a.development"), t("v3.dev.sub")) + `
    <div class="filters">
      <label>${esc(t("common.cycle"))}<select class="input" id="dc">${options(ctx.meta.cycles.map((c) => ({ value: c.id, label: cyc(c) })), F.dcycle || "")}</select></label>
      <label>${esc(t("v3.dev.approval"))}<select class="input" id="da">${options(["PROPOSED", "APPROVED", "REJECTED"], F.dapproval || "", (c) => t("v3.approval." + c))}</select></label>
      <label>${esc(t("v3.dev.progress"))}<select class="input" id="dp">${options(ctx.meta.dev_progress, F.dprogress || "", (c) => t("v3.progress." + c))}</select></label></div>
    <section class="card"><div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("common.employee_name"))}</th><th>${esc(t("common.cycle"))}</th>
      <th>${esc(t("v3.dev.strength"))}</th><th>${esc(t("v3.dev.area"))}</th><th>${esc(t("plan.q1"))}</th><th>${esc(t("v3.dev.action"))}</th><th>${esc(t("v3.dev.responsible"))}</th>
      <th>${esc(t("v3.dev.target"))}</th><th>${esc(t("v3.dev.progress"))}</th><th>${esc(t("v3.dev.approval"))}</th></tr></thead><tbody>
      ${list.map((p) => `<tr><td><a href="#/employee/${p.employee_id}">${esc(p.employee_name)}</a></td><td class="nowrap">${esc(cyc(p))}</td>
        <td>${esc(compLabel(p.strength))}${p.value_outcome ? `<span class="sub">${esc(t("valout." + p.value_outcome))}</span>` : ""}</td><td>${esc(compLabel(p.development_area))}</td>
        <td>${p.contribution_area ? esc(t("happy." + p.contribution_area)) + (p.contribution_component ? `<span class="sub">${esc(t(`happy.${p.contribution_area}.${p.contribution_component}`))}</span>` : "") : "–"}</td>
        <td>${esc(p.action)}${p.verification ? `<span class="sub">${esc(t("verify.status"))}: ${esc(t("verify." + p.verification))}</span>` : ""}${p.follow_up ? `<span class="sub">${esc(p.follow_up)}</span>` : ""}<span class="sub">${esc(t("v3.dev.changes", { n: p.changes }))}</span></td>
        <td>${esc(p.responsible_name || "–")}</td><td class="nowrap">${esc(p.target_date || "–")}</td><td>${progressChip(p.progress)}</td>
        <td>${p.approval === "PROPOSED" && canM ? `<button class="btn-link" data-ap="${p.id}" data-v="APPROVED">${esc(t("v3.approve"))}</button>
          <button class="btn-link" data-ap="${p.id}" data-v="REJECTED">${esc(t("v3.reject"))}</button>` : esc(t("v3.approval." + p.approval))}</td></tr>`).join("")
        || `<tr><td colspan="10" class="muted">${esc(t("common.none"))}</td></tr>`}</tbody></table></div></section>`;
  const redraw = () => development(main, _id, ctx);
  main.querySelector("#dc").onchange = (e) => { F.dcycle = e.target.value; redraw(); };
  main.querySelector("#da").onchange = (e) => { F.dapproval = e.target.value; redraw(); };
  main.querySelector("#dp").onchange = (e) => { F.dprogress = e.target.value; redraw(); };
  main.querySelectorAll("[data-ap]").forEach((b) => b.onclick = async () => {
    try { await put("/api/development/" + b.dataset.ap, { approval: b.dataset.v }); toast(t("v3.saved")); redraw(); } catch (x) { toast(errMsg(x), "err"); }
  });
}

// ================================================================ 3.6 Nine-Box + calibration
async function ninebox(main, _id, ctx) {
  if (!F.cycle_id) F.cycle_id = ctx.meta.latest_cycle_id;
  const d = await get("/api/admin/ninebox" + qs({ year: "", reviewer_type: "" }));
  const view = F.nbview || "system";
  const counts = Object.fromEntries(Object.entries(d[view]).map(([b, v]) => [b, v.n]));
  const moved = (p) => p.previous_box && (p.final_box || p.system_box) !== p.previous_box;
  main.innerHTML = head(t("v3.a.ninebox"), t("v3.nb.sub")) + filterBar(ctx) + `
    <div class="seg-ctl" role="group">${["system", "final"].map((v) => `<button type="button" data-v="${v}" class="${view === v ? "on" : ""}">${esc(t("v3.nb.view." + v))}</button>`).join("")}</div>
    <div class="grid2"><section class="card">${nineBoxGrid(null, counts)}
      <p class="muted small">${esc(t("v3.nb.counts", { n: d.n, cal: d.calibrated }))}</p></section>
      <section class="card"><h2>${esc(t("v3.nb.dist"))}</h2><table class="tbl"><thead><tr><th>${esc(t("report.nine_box"))}</th>
        <th class="num">${esc(t("v3.nb.view.system"))}</th><th class="num">%</th><th class="num">${esc(t("v3.nb.view.final"))}</th><th class="num">%</th></tr></thead><tbody>
        ${BOX_ORDER.map((b) => `<tr><td>${boxChip(b)}</td><td class="num">${(d.system[b] || {}).n || 0}</td><td class="num">${(d.system[b] || {}).pct || 0}%</td>
          <td class="num">${(d.final[b] || {}).n || 0}</td><td class="num">${(d.final[b] || {}).pct || 0}%</td></tr>`).join("")}</tbody></table></section></div>
    <section class="card"><h2>${esc(t("v3.nb.people"))}</h2><p class="muted small">${esc(t("v3.nb.never"))}</p><div class="tscroll"><table class="tbl"><thead><tr>
      <th>${esc(t("common.employee_name"))}</th><th class="num">M</th><th class="num">P</th><th class="num">A</th><th>${esc(t("v3.box.previous"))}</th>
      <th>${esc(t("v3.box.system"))}</th><th>${esc(t("v3.box.proposed"))}</th><th>${esc(t("v3.box.final"))}</th><th></th></tr></thead><tbody>
      ${d.people.map((p) => `<tr><td><a href="#/employee/${p.employee_id}">${esc(p.full_name)}</a><span class="sub">${esc(t("position." + p.position_code))} · ${esc(p.outlet_code)}</span></td>
        <td class="num">${fmt(p.mindset)}</td><td class="num">${fmt(p.passion)}</td><td class="num">${fmt(p.ability)}</td>
        <td>${p.previous_box ? boxChip(p.previous_box) : "–"}${moved(p) ? ' <span class="mv">↕</span>' : ""}</td><td>${boxChip(p.system_box)}</td>
        <td>${p.proposed_box ? boxChip(p.proposed_box) : "–"}</td><td>${p.final_box ? boxChip(p.final_box) : "–"}</td>
        <td>${ctx.can("CALIBRATE") ? `<a href="#/admin/calibrate/${p.employee_id}">${esc(t("v3.cal.open"))}</a>` : ""}</td></tr>`).join("")}</tbody></table></div></section>`;
  bindFilters(main, () => ninebox(main, _id, ctx));
  main.querySelectorAll("[data-v]").forEach((b) => b.onclick = () => { F.nbview = b.dataset.v; ninebox(main, _id, ctx); });
}

async function calibrate(main, eid, ctx) {
  if (!F.cycle_id) F.cycle_id = ctx.meta.latest_cycle_id;
  const d = await get(`/api/admin/calibration/${eid}` + qs({ outlet_id: "", department_id: "", country_code: "", position_code: "", year: "", reviewer_type: "" }));
  const e = d.employee;
  const conf = d.confidence || {};
  main.innerHTML = `<p><a href="#/admin/ninebox">← ${esc(t("v3.a.ninebox"))}</a></p>` + head(t("v3.cal.title", { name: e.full_name }),
    `${e.employee_no} · ${posLabel(e)} · ${e.outlet_name}`) + filterBar(ctx, ["cycle"]) + `
    <div class="boxes3 big"><div class="kpi"><span>${esc(t("v3.box.system"))}</span><b class="kpi-chip">${boxChip(d.system_box)}</b></div>
      <div class="kpi"><span>${esc(t("v3.box.proposed"))}</span><b class="kpi-chip">${d.proposed_box ? boxChip(d.proposed_box) : "–"}</b></div>
      <div class="kpi"><span>${esc(t("v3.box.final"))}</span><b class="kpi-chip">${d.final_box ? boxChip(d.final_box) : "–"}</b></div>
      <div class="kpi"><span>${esc(t("v3.conf.title"))}</span><b>${conf.level ? esc(t("v3.conf." + conf.level)) : "–"}</b><small>${esc(t("v3.conf.provisional"))}</small></div></div>
    <div class="grid2">
      <section class="card"><h2>${esc(t("v3.cal.originals"))}</h2><p class="muted small">${esc(t("v3.cal.originals_note"))}</p>
        <p class="small">${esc(t("v3.cal.dev_item_note", { code: d.core_dev_item.code, min: d.core_dev_item.min.toFixed(1) }))}</p>
        <table class="tbl"><thead><tr><th>${esc(t("common.reviewer_type"))}</th><th>${esc(t("v3.cyc.reviewer"))}</th><th class="num">M</th><th class="num">P</th>
          <th class="num">A</th><th class="num" title="${esc(t("v3.cal.dev_item_note", { code: d.core_dev_item.code, min: d.core_dev_item.min.toFixed(1) }))}">${esc(d.core_dev_item.code)}</th><th class="num">2.0</th><th>${esc(t("report.nine_box"))}</th></tr></thead><tbody>
          ${d.originals.map((o) => `<tr${o.superseded_by ? ' class="superseded"' : ""}><td>${esc(t("reviewer." + o.reviewer_type))}</td>
            <td>${esc(o.reviewer_name || t("v3.hist.anon", { group: t("reviewer." + o.reviewer_type) }))}${o.superseded_by ? `<span class="sub">${esc(t("v3.hist.replaced"))}</span>` : ""}</td>
            <td class="num">${fmt(o.mindset)}</td><td class="num">${fmt(o.passion)}</td><td class="num">${fmt(o.ability)}</td>
            <td class="num${o.a8 != null && o.a8 < d.core_dev_item.min ? " below" : ""}">${o.a8 == null ? "–" : o.a8 + (o.a8 >= d.core_dev_item.min ? " ✓" : " ✕")}</td><td class="num">${fmt(o.role_score)}</td>
            <td>${boxChip(o.box_code)} <a href="#/assessment/${o.id}">↗</a></td></tr>`).join("")}</tbody></table>
        <h3>${esc(t("v3.cal.disagreement"))}</h3>
        ${(d.talent || []).length ? `<table class="tbl"><thead><tr><th></th>${["SELF", "MANAGER", "PEER", "DIRECT_REPORT"].map((g) =>
          `<th class="num">${esc(t("reviewer." + g))} <small>(n=${(d.group_counts || {})[g] || 0})</small></th>`).join("")}</tr></thead><tbody>
          ${d.talent.map((x) => `<tr><td>${esc(t("talent." + x.code))}</td>${["SELF", "MANAGER", "PEER", "DIRECT_REPORT"].map((g) =>
            `<td class="num">${fmt(((x.groups || {})[g] || {}).avg)}</td>`).join("")}</tr>`).join("")}</tbody></table>` : `<p class="muted">${esc(t("common.none"))}</p>`}
        <h3>${esc(t("v3.cal.evidence"))}</h3>
        <p class="muted small">${esc(t("guide.human_review"))}</p>
        ${d.evidence.length ? `<ul class="ev-list">${d.evidence.map((x) => `<li><b>${esc(x.question_code)} = ${esc(x.rating_code)}</b>
          ${evidenceLine({ level: x.evidence_level, action: x.evidence_action, outcome: x.evidence_outcome, type: x.evidence_type, note: x.evidence_note })}</li>`).join("")}</ul>`
          : `<p class="muted">${esc(t("v3.cal.no_evidence"))}</p>`}
        <h3>${esc(t("v3.conf.title"))}: ${conf.level ? esc(t("v3.conf." + conf.level)) : "–"} <small class="muted">${esc(t("v3.conf.provisional"))}</small></h3>
        ${conf.needs_review ? `<p class="warn-text small">${esc(t("v3.conf.review"))}</p>` : ""}
        <ul class="plain">${Object.entries(conf.factors || {}).map(([k, v]) => `<li>${esc(t("v3.conf.f." + k))}: <b>${v == null ? "–" : Math.round(v * 100) + "%"}</b></li>`).join("")}</ul>
      </section>
      <section class="card"><h2>${esc(t("v3.cal.decide"))}</h2>
        ${ctx.can("CALIBRATE") ? `<form id="calf"><label class="field"><span>${esc(t("v3.box.final"))}</span>
          <select class="input" id="c_box" required>${options(BOX_ORDER, d.final_box || "", (c) => t("box." + c))}</select></label>
          <label class="field"><span>${esc(t("v3.cal.justification"))} *</span><textarea class="input" id="c_why" rows="3" maxlength="500" required></textarea></label>
          <div class="actions"><button class="btn" type="submit">${esc(t("v3.cal.record"))}</button></div>
          <p class="muted small">${esc(t("v3.cal.note"))}</p></form>` : ""}
        <h3>${esc(t("v3.cal.decisions"))}</h3>
        ${d.decisions.length ? `<ul class="timeline">${d.decisions.map((k) => `<li><b>${esc(t(k.kind === "FINAL" ? "v3.box.final" : "v3.box.proposed"))}</b>
          ${boxChip(k.box_code)} <small class="muted">${esc(t("v3.cal.was", { box: t("box." + k.system_box) }))} · ${esc(k.decided_by_name || "")} · ${esc(k.decided_at.slice(0, 10))}</small>
          <p>${esc(k.justification)}</p></li>`).join("")}</ul>` : `<p class="muted">${esc(t("common.none"))}</p>`}
        <h3>${esc(t("v3.cal.movement"))}</h3>
        <table class="tbl"><thead><tr><th>${esc(t("common.cycle"))}</th><th>${esc(t("v3.box.system"))}</th><th>${esc(t("v3.box.proposed"))}</th><th>${esc(t("v3.box.final"))}</th></tr></thead><tbody>
          ${d.movement.map((m) => `<tr><td class="nowrap">${esc(cyc(m))}</td><td>${boxChip(m.box_code)}</td><td>${m.proposed_box ? boxChip(m.proposed_box) : "–"}</td>
            <td>${m.final_box ? boxChip(m.final_box) : "–"}</td></tr>`).join("")}</tbody></table>
      </section></div>`;
  bindFilters(main, () => calibrate(main, eid, ctx));
  const f = main.querySelector("#calf");
  if (f) f.onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      await post("/api/admin/calibration", { employee_id: eid, cycle_id: Number(F.cycle_id), box_code: f.querySelector("#c_box").value,
        justification: f.querySelector("#c_why").value });
      toast(t("v3.saved")); calibrate(main, eid, ctx);
    } catch (x) { toast(errMsg(x), "err"); }
  };
}

// ================================================================ 3.7 360
async function threeSixty(main, _id, ctx) {
  if (!F.cycle_id) F.cycle_id = ctx.meta.latest_cycle_id;
  const d = await get("/api/admin/360" + qs({ year: "", reviewer_type: "", country_code: "" }));
  const G = ["SELF", "MANAGER", "PEER", "DIRECT_REPORT"];
  const only = F.only360 === "1";
  const people = only ? d.people.filter((p) => p.material.length) : d.people;
  main.innerHTML = head(t("v3.a.360"), t("v3.360.sub", { gap: d.gap_threshold.toFixed(1) })) + filterBar(ctx, ["cycle", "outlet", "department", "position"]) + `
    <label class="chk"><input type="checkbox" id="only"${only ? " checked" : ""}> ${esc(t("v3.360.only"))}</label>
    <section class="card"><div class="tscroll"><table class="tbl tbl-360"><thead><tr><th rowspan="2">${esc(t("common.employee_name"))}</th>
      ${G.map((g) => `<th colspan="3" class="grp">${esc(t("reviewer." + g))}</th>`).join("")}<th rowspan="2">${esc(t("v3.360.material"))}</th></tr>
      <tr>${G.map(() => `<th class="num">M</th><th class="num">P</th><th class="num">A</th>`).join("")}</tr></thead><tbody>
      ${people.map((p) => `<tr><td><a href="#/360/${p.employee_id}">${esc(p.full_name)}</a></td>
        ${G.map((g) => { const v = p.groups[g]; return v ? ["mindset", "passion", "ability"].map((k, i) => `<td class="num${p.material.some((f) => f.dimension === k && (f.high === g || f.low === g)) ? " hl" : ""}">${fmt(v[k])}${i === 0 ? `<small class="n">n=${v.n}</small>` : ""}</td>`).join("")
          : `<td colspan="3" class="muted tc">–</td>`; }).join("")}
        <td>${p.material.map((f) => `<span class="chip tone-r1">${esc(t("talent." + f.dimension))} ${f.gap.toFixed(1)}</span>`).join(" ") || "–"}</td></tr>`).join("")}
      </tbody></table></div><p class="muted small">${esc(t("v3.360.note"))}</p></section>`;
  bindFilters(main, () => threeSixty(main, _id, ctx));
  main.querySelector("#only").onchange = (e) => { F.only360 = e.target.checked ? "1" : ""; threeSixty(main, _id, ctx); };
}

// ================================================================ 3.8 culture
async function culture(main, _id, ctx) {
  if (!F.cycle_id) F.cycle_id = ctx.meta.latest_cycle_id;
  const by = F.cby || "outlet";
  const d = await get("/api/admin/culture" + qs({ by, year: "", reviewer_type: "" }));
  const cell = (v) => v == null ? `<td class="num muted insuff">${esc(t("v3.insufficient_short"))}</td>`
    : `<td class="num heat" data-band="${v < 2.5 ? 1 : v < 3 ? 2 : v < 3.6 ? 3 : v < 4.2 ? 4 : 5}">${fmt(v)}</td>`;
  const rowsHtml = by === "trend"
    ? d.series.map((s) => `<tr><td class="nowrap">${esc(s.label)} <small class="muted">n=${s.n}</small></td>${d.dimensions.map((k) => cell(s.values[k])).join("")}</tr>`).join("")
    : d.groups.map((g) => `<tr><td>${by === "employee" ? `<a href="#/employee/${g.key}">${esc(g.label)}</a>` : esc(by === "department" ? t("department." + g.label) : by === "org" ? t("v3.cul.org") : g.label)}
        <small class="muted">n=${g.n}</small></td>${d.dimensions.map((k) => cell(g.values[k])).join("")}</tr>`).join("");
  main.innerHTML = head(t("v3.a.culture"), t("v3.cul.sub", { n: d.min_group })) + `
    <div class="seg-ctl" role="group">${["employee", "outlet", "department", "org", "trend"].map((v) => `<button type="button" data-by="${v}" class="${by === v ? "on" : ""}">${esc(t("v3.cul.by." + v))}</button>`).join("")}</div>
    ${filterBar(ctx, by === "trend" ? ["outlet", "department", "position"] : ["cycle", "outlet", "department", "country", "position"])}
    <section class="card"><div class="tscroll"><table class="tbl tbl-c"><thead><tr><th></th>${d.dimensions.map((k) => `<th class="rot">${esc(t("dim." + k))}</th>`).join("")}</tr></thead>
      <tbody>${rowsHtml || `<tr><td class="muted">${esc(t("v3.insufficient"))}</td></tr>`}</tbody></table></div>
      <p class="muted small">${esc(t("v3.cul.note"))}</p></section>`;
  bindFilters(main, () => culture(main, _id, ctx));
  main.querySelectorAll("[data-by]").forEach((b) => b.onclick = () => { F.cby = b.dataset.by; culture(main, _id, ctx); });
}

// ================================================================ 3.10 reports
const REPORTS = ["completion", "dimensions", "culture", "ninebox", "reviewers", "development", "role"];

async function reports(main, _id, ctx) {
  if (!F.cycle_id) F.cycle_id = ctx.meta.latest_cycle_id;
  main.innerHTML = head(t("v3.a.reports"), t("v3.rep.sub")) + filterBar(ctx) + `
    <section class="card"><table class="tbl"><thead><tr><th>${esc(t("v3.rep.report"))}</th><th></th></tr></thead><tbody>
      ${REPORTS.map((r) => `<tr><td><b>${esc(t("v3.rep." + r))}</b><span class="sub">${esc(t("v3.rep." + r + ".d"))}</span></td>
        <td class="nowrap"><button class="btn-ghost" data-r="${r}" data-fmt="csv">CSV</button> <button class="btn-ghost" data-r="${r}" data-fmt="xlsx">Excel</button></td></tr>`).join("")}
    </tbody></table><p class="muted small">${esc(t("v3.rep.note"))}</p></section>`;
  bindFilters(main, () => reports(main, _id, ctx));
  main.querySelectorAll("[data-r]").forEach((b) => b.onclick = async () => {
    b.disabled = true;
    try {
      const r = await get(`/api/admin/export/${b.dataset.r}` + qs({ format: b.dataset.fmt, year: "", reviewer_type: "" }));
      const bin = Uint8Array.from(atob(r.data_b64), (c) => c.charCodeAt(0));
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([bin], { type: r.mime }));
      a.download = r.filename;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
      toast(t("v3.rep.done", { n: r.rows }));
    } catch (x) { toast(errMsg(x), "err"); }
    b.disabled = false;
  });
}

// ================================================================ 3.4 / 3.5 configuration
async function questions(main, _id, ctx) {
  const d = await get("/api/admin/questions");
  main.innerHTML = head(t("v3.a.questions"), t("v3.q.sub", { v: d.version })) + `
    <section class="card"><h2>${esc(t("v3.q.versions"))}</h2><table class="tbl"><thead><tr><th>${esc(t("v3.q.version"))}</th><th>${esc(t("v3.emp.status"))}</th>
      <th>${esc(t("v3.when"))}</th><th>${esc(t("v3.q.note"))}</th></tr></thead><tbody>
      ${d.versions.map((v) => `<tr><td><b>${esc(v.version)}</b></td><td>${esc(t("v3.qv." + v.status))}</td><td>${esc((v.approved_at || "").slice(0, 10))}</td><td>${esc(v.note || "")}</td></tr>`).join("")}
    </tbody></table></section>
    ${d.changes.length ? `<section class="card"><h2>${esc(t("v3.q.changes"))}</h2><table class="tbl"><thead><tr><th>${esc(t("v3.q.question"))}</th><th>${esc(t("v3.emp.old"))}</th>
      <th>${esc(t("v3.emp.new"))}</th><th>${esc(t("v3.by"))}</th><th>${esc(t("v3.emp.status"))}</th></tr></thead><tbody>
      ${d.changes.map((k) => `<tr><td>${esc(k.question_code)} · ${esc(t("lang." + k.lang))}</td><td>${esc(k.old_text || "")}</td><td>${esc(k.new_text)}${k.reason ? `<span class="sub">${esc(k.reason)}</span>` : ""}</td>
        <td>${esc(k.proposed_by_name || "")}</td><td>${k.status === "PROPOSED" && d.can_approve ? `<button class="btn-link" data-dec="${k.id}" data-v="APPROVED">${esc(t("v3.approve"))}</button>
          <button class="btn-link" data-dec="${k.id}" data-v="REJECTED">${esc(t("v3.reject"))}</button>` : esc(t("v3.approval." + k.status)) + (k.version ? " · " + esc(k.version) : "")}</td></tr>`).join("")}
    </tbody></table></section>` : ""}
    ${d.sections.map((s) => `<section class="card"><h2>${esc(t("section." + s.code))} <small class="muted">${esc(s.rule === "ALL" ? t("v3.q.all") : t("roleset." + s.rule.slice(5)))}</small></h2>
      <table class="tbl"><thead><tr><th>${esc(t("v3.q.code"))}</th><th>English</th><th>简体中文</th>${d.can_propose ? "<th></th>" : ""}</tr></thead><tbody>
      ${s.questions.map((q) => `<tr><td><b>${esc(q.code)}</b></td><td>${esc(q.text.en || "")}</td><td>${esc(q.text["zh-Hans"] || "")}</td>
        ${d.can_propose ? `<td><button class="btn-link" data-prop="${q.code}">${esc(t("v3.q.propose"))}</button></td>` : ""}</tr>`).join("")}</tbody></table></section>`).join("")}
    <p class="muted small">${esc(t("v3.q.rule"))}</p>`;
  main.querySelectorAll("[data-prop]").forEach((b) => b.onclick = async () => {
    const lang = prompt(t("v3.q.which_lang"), "en");
    if (!lang || !["en", "zh-Hans"].includes(lang)) return;
    const text = prompt(t("v3.q.new_text"));
    if (!text) return;
    const reason = prompt(t("v3.reason")) || "";
    try { await post("/api/admin/questions/changes", { question_code: b.dataset.prop, lang, new_text: text, reason }); toast(t("v3.q.proposed")); questions(main, _id, ctx); }
    catch (x) { toast(errMsg(x), "err"); }
  });
  main.querySelectorAll("[data-dec]").forEach((b) => b.onclick = async () => {
    try { await put("/api/admin/questions/changes/" + b.dataset.dec, { decision: b.dataset.v }); toast(t("v3.saved")); questions(main, _id, ctx); }
    catch (x) { toast(errMsg(x), "err"); }
  });
}

async function scoring(main) {
  const d = await get("/api/admin/scoring");
  main.innerHTML = head(t("v3.a.scoring"), t("v3.sc.sub")) + `
    <div class="grid2">
      <section class="card"><h2>${esc(t("v3.sc.thresholds"))}</h2><ul class="plain">
        <li>${esc(t("level.HIGH"))}: ≥ ${d.thresholds.high_min.toFixed(2)}</li><li>${esc(t("level.MEDIUM"))}: ${d.thresholds.medium_min.toFixed(2)} – ${(d.thresholds.high_min - 0.01).toFixed(2)}</li>
        <li>${esc(t("level.LOW"))}: &lt; ${d.thresholds.medium_min.toFixed(2)}</li></ul>
        <h3>${esc(t("v3.sc.talent"))}</h3><ul class="plain">${Object.entries(d.talent).map(([k, v]) => `<li>${esc(t("talent." + k))} = ${esc(t("v3.sc.avg"))} (${v.join(", ")})</li>`).join("")}</ul>
        <h3>${esc(t("v3.sc.core"))}</h3><p>${esc(t("v3.sc.core_rule", Object.assign({}, d.core_rule, { fallback: t("box." + d.core_rule.fallback),
          mindset: d.core_rule.mindset.toFixed(2), passion: d.core_rule.passion.toFixed(2), ability: d.core_rule.ability.toFixed(2),
          dev_min: d.core_rule.dev_min.toFixed(2) })))}</p>
        <h3>${esc(t("v3.sc.no"))}</h3><p>${esc(t("v3.sc.no_rule"))}</p>
        <h3>${esc(t("v3.sc.evidence"))}</h3><p>${esc(t("v3.sc.evidence_rule"))}</p></section>
      <section class="card"><h2>${esc(t("v3.sc.ninebox"))}</h2><table class="tbl"><thead><tr><th>${esc(t("talent.mindset"))}</th><th>${esc(t("talent.ability"))}</th><th>${esc(t("report.nine_box"))}</th></tr></thead><tbody>
        ${d.nine_box.map((r) => `<tr><td>${esc(t("level." + r.mindset))}</td><td>${esc(t("level." + r.ability))}</td><td>${boxChip(r.box)}</td></tr>`).join("")}</tbody></table>
        <h3>${esc(t("v3.sc.culture"))}</h3><ul class="plain">${d.culture.map((c) => `<li>${esc(t("dim." + c.code))}: ${c.items.join(", ")}</li>`).join("")}</ul>
        <h3>${esc(t("v3.conf.title"))} <small class="muted">${esc(t("v3.conf.provisional"))}</small></h3>
        <p>${esc(t("v3.sc.conf", { h: d.confidence.high, m: d.confidence.medium }))}</p></section></div>
    <p class="muted small">${esc(t("v3.sc.readonly"))}</p>`;
}

// ================================================================ permissions
async function users(main, _id, ctx) {
  const d = await get("/api/admin/users");
  const uq = (F.uq || "").toLowerCase();
  const list = d.users.filter((u) => !uq || (u.full_name + " " + u.employee_no).toLowerCase().includes(uq));
  const ed = editing && editing.user ? d.users.find((u) => u.id === editing.user) : null;
  main.innerHTML = head(t("v3.a.users"), t("v3.u.sub")) + `
    ${ed ? `<section class="card"><h2>${esc(ed.full_name)} · ${esc(ed.employee_no)}</h2>
      <form id="uf"><div class="fgrid"><label class="field"><span>${esc(t("v3.level"))}</span><select class="input" name="level">${options(d.levels, ed.perm_level, (l) => t("v3.level." + l), { placeholder: false })}</select></label>
        <label class="field span2"><span>${esc(t("v3.reason"))} *</span><input class="input" name="reason" required maxlength="200"></label></div>
        <table class="tbl"><thead><tr><th>${esc(t("v3.u.cap"))}</th><th>${esc(t("v3.u.default"))}</th><th>${esc(t("v3.u.override"))}</th></tr></thead><tbody>
        ${d.caps.map((c) => { const def = d.defaults[ed.perm_level].includes(c); const ov = ed.overrides[c];
          return `<tr><td>${esc(t("v3.cap." + c))}<span class="sub">${esc(c)}</span></td><td>${yes(def)}</td><td><select class="input input-sm" data-cap="${c}">
            ${options([{ value: "", label: t("v3.u.inherit") }, { value: "1", label: t("v3.u.grant") }, { value: "0", label: t("v3.u.remove") }],
              ov === true ? "1" : ov === false ? "0" : "", null, { placeholder: false })}</select></td></tr>`; }).join("")}</tbody></table>
        <div class="actions"><button class="btn" type="submit">${esc(t("v3.save"))}</button><button type="button" class="btn-ghost" id="ucancel">${esc(t("v3.cancel"))}</button>
          <button type="button" class="btn-ghost" id="tmp">${esc(t("v3.u.temp_pw"))}</button></div>
        <p class="muted small">${esc(t("v3.u.note"))}</p></form></section>` : ""}
    <div class="filters"><label>${esc(t("v3.search"))}<input class="input" id="uq" value="${esc(F.uq || "")}"></label></div>
    <section class="card"><div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("common.employee_name"))}</th><th>${esc(t("v3.level"))}</th>
      <th>${esc(t("v3.u.caps"))}</th><th>${esc(t("v3.u.password"))}</th><th></th></tr></thead><tbody>
      ${list.map((u) => `<tr><td>${esc(u.full_name)}<span class="sub">${esc(u.employee_no)} · ${esc(posLabel(u))} · ${esc(u.outlet_name)}</span></td>
        <td><span class="role lv-${u.perm_level.toLowerCase()}">${esc(t("v3.level." + u.perm_level))}</span>
          ${Object.keys(u.overrides).length ? `<span class="sub">${esc(t("v3.u.custom"))}</span>` : ""}</td>
        <td class="small">${u.caps.length ? u.caps.map((c) => esc(t("v3.cap." + c))).join(" · ") : esc(t("v3.u.none"))}</td>
        <td>${yes(u.has_password)}</td><td><button class="btn-link" data-u="${u.id}">${esc(t("v3.edit"))}</button></td></tr>`).join("")}</tbody></table></div></section>
    <section class="card"><h2>${esc(t("v3.u.levels"))}</h2><table class="tbl"><thead><tr><th>${esc(t("v3.level"))}</th><th>${esc(t("v3.u.caps"))}</th></tr></thead><tbody>
      ${d.levels.map((l) => `<tr><td>${esc(t("v3.level." + l))}</td><td class="small">${d.defaults[l].map((c) => esc(t("v3.cap." + c))).join(" · ") || esc(t("v3.u.none"))}</td></tr>`).join("")}
    </tbody></table><p class="muted small">${esc(t("v3.u.levels_note"))}</p></section>`;
  const redraw = () => users(main, _id, ctx);
  main.querySelector("#uq").onchange = (e) => { F.uq = e.target.value; redraw(); };
  main.querySelectorAll("[data-u]").forEach((b) => b.onclick = () => { editing = { user: Number(b.dataset.u) }; redraw(); window.scrollTo(0, 0); });
  const f = main.querySelector("#uf");
  if (!f) return;
  f.querySelector("#ucancel").onclick = () => { editing = null; redraw(); };
  f.querySelector("#tmp").onclick = async () => {
    if (!confirm(t("v3.u.temp_confirm"))) return;
    try { const r = await post(`/api/admin/users/${ed.id}/password`); alert(t("v3.u.temp_show", { pw: r.temporary_password })); }
    catch (x) { toast(errMsg(x), "err"); }
  };
  f.onsubmit = async (e) => {
    e.preventDefault();
    const caps = {};
    f.querySelectorAll("[data-cap]").forEach((s) => {
      const cur = ed.overrides[s.dataset.cap];
      const want = s.value === "1" ? true : s.value === "0" ? false : null;
      if (want !== (cur === undefined ? null : cur)) caps[s.dataset.cap] = want;
    });
    try {
      await put("/api/admin/users/" + ed.id, { level: f.querySelector("[name=level]").value, caps, reason: f.querySelector("[name=reason]").value });
      editing = null; toast(t("v3.saved")); redraw();
    } catch (x) { toast(errMsg(x), "err"); }
  };
}

// ================================================================ audit log
async function audit(main, _id) {
  const d = await get("/api/admin/audit" + (F.aact ? "?action=" + F.aact : ""));
  main.innerHTML = head(t("v3.a.audit"), t("v3.audit.sub")) + `
    <div class="filters"><label>${esc(t("v3.audit.action"))}<select class="input" id="aa">${options(d.actions, F.aact || "", (a) => t("v3.act." + a))}</select></label></div>
    <section class="card"><div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("v3.when"))}</th><th>${esc(t("v3.by"))}</th><th>${esc(t("v3.audit.action"))}</th>
      <th>${esc(t("v3.audit.target"))}</th><th>${esc(t("v3.audit.detail"))}</th></tr></thead><tbody>
      ${d.entries.map((r) => `<tr><td class="nowrap">${esc(r.at.replace("T", " ").slice(0, 19))}</td><td>${esc(r.user_name || "–")}</td><td>${esc(t("v3.act." + r.action))}</td>
        <td>${esc(r.target_type || "")} ${esc(r.target_id || "")}</td><td class="small"><code>${esc(r.detail ? JSON.stringify(r.detail) : "")}</code></td></tr>`).join("")
        || `<tr><td colspan="5" class="muted">${esc(t("common.none"))}</td></tr>`}</tbody></table></div>
      <p class="muted small">${esc(t("v3.audit.note"))}</p></section>`;
  main.querySelector("#aa").onchange = (e) => { F.aact = e.target.value; audit(main, _id); };
}
