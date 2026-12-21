// The five HQ dashboards. Data is already scoped to the viewer by the API.
import { t } from "../i18n.js?v=02c589f05d4f";
import { get, post, del, onSessionChange } from "../api.js?v=02c589f05d4f";
import { esc, fmt, options, cycleLabel, boxChip, BOX_ORDER, toast, errMsg, combobox, nineBoxGrid, boxTone } from "../ui.js?v=02c589f05d4f";
import { lineChart, stackedBars, heat, heatLegend } from "../charts.js?v=02c589f05d4f";

const TABS = ["distribution", "culture", "pipeline", "risk", "trend", "contribution"];
const st = { cycle: null, by: "outlet", grain: "Q", trendView: "scores", cf: {} };
let scopeEmployees = null;
onSessionChange(() => { st.cycle = null; scopeEmployees = null; });

const groupLabel = (by, g) => by === "department" ? t("department." + g.key) : by === "country" ? t("country." + g.key) : g.label;

export async function renderDashboard(main, [tab], ctx) {
  if (!TABS.includes(tab)) { location.hash = "#/dash/distribution"; return; }
  const { meta } = ctx;
  // Team reports (no organisation-wide access) show published cycles only; the server enforces the same rule
  const orgWide = ctx.can("VIEW_ORG");
  const visible = orgWide ? meta.cycles : meta.cycles.filter((c) => c.results_released);
  if (!st.cycle || !visible.some((c) => c.id === st.cycle)) st.cycle = orgWide ? meta.latest_cycle_id : meta.latest_released_cycle_id;
  const rated = visible.filter((c) => c.n > 0);
  const cycles = rated.length ? rated : visible.slice(0, 1);   // before any ratings: show the current cycle
  const cyc = cycles.find((c) => c.id === st.cycle);
  const byCtl = `<label>${esc(t("common.group_by"))}<select id="by" class="input">${options(
    ["outlet", "department", "country"].map((b) => ({ value: b, label: t("common." + b) })), st.by, null, { placeholder: false })}</select></label>`;
  const grainCtl = `<div class="seg-ctl" role="group" aria-label="${esc(t("trend.grain"))}">${["Q", "H", "Y"].map((g) =>
    `<button type="button" data-grain="${g}" class="${st.grain === g ? "on" : ""}" aria-pressed="${st.grain === g}">${esc(t("trend.grain." + g))}</button>`).join("")}</div>`;
  const cycleCtl = `<label>${esc(t("common.cycle"))}<select id="cyc" class="input">${options(cycles.map((c) => ({ value: c.id, label: cycleLabel(c) })), st.cycle, null, { placeholder: false })}</select></label>`;

  main.innerHTML = `
    <div class="page-head"><h1>${esc(t("nav.dashboards"))}</h1>
      <div class="filters">${tab === "trend" ? grainCtl : cycleCtl}${tab === "distribution" || tab === "culture" ? byCtl : ""}${tab === "contribution" ? cfFilters(meta) : ""}</div></div>
    <nav class="tabs" role="tablist">${TABS.map((x) => `<a role="tab" href="#/dash/${x}" class="${x === tab ? "on" : ""}" aria-selected="${x === tab}">${esc(t("dash." + x))}</a>`).join("")}</nav>
    <div id="dash"><p class="muted pad">${esc(t("common.loading"))}</p></div>
    <p class="note">${esc(t("common.official_note"))}</p>`;
  const cycSel = main.querySelector("#cyc");
  if (cycSel) cycSel.onchange = () => { st.cycle = Number(cycSel.value); renderDashboard(main, [tab], ctx); };
  const bySel = main.querySelector("#by");
  if (bySel) bySel.onchange = () => { st.by = bySel.value; renderDashboard(main, [tab], ctx); };
  main.querySelectorAll("[data-grain]").forEach((b) => b.onclick = () => { st.grain = b.dataset.grain; renderDashboard(main, [tab], ctx); });

  const el = main.querySelector("#dash");
  const q = `cycle_id=${st.cycle}&by=${st.by}`;
  const label = cyc ? cycleLabel(cyc) : "";
  if (tab === "distribution") return distribution(el, await get("/api/dashboard/distribution?" + q), label);
  if (tab === "culture") return culture(el, await get("/api/dashboard/culture?" + q), label);
  if (tab === "pipeline") return pipeline(el, await get("/api/dashboard/pipeline?" + q), ctx, main);
  if (tab === "risk") return risk(el, await get("/api/dashboard/risk?" + q), ctx, main);
  if (tab === "trend") return trend(el, await get("/api/dashboard/trend?grain=" + st.grain));
  if (tab === "contribution") {
    main.querySelectorAll("[data-cf]").forEach((s) => s.onchange = () => { st.cf[s.dataset.cf] = s.value; renderDashboard(main, [tab], ctx); });
    const extra = Object.entries(st.cf).filter(([, v]) => v).map(([k, v]) => `&${k}=${encodeURIComponent(v)}`).join("");
    return contribution(el, await get(`/api/dashboard/contribution?cycle_id=${st.cycle}${extra}`), label);
  }
}

// ---------------------------------------------------------------- 6. Talent Contribution & Growth (V3.2 8, V3.1 8)
function cfFilters(meta) {
  const sel = (k, label, list) => `<label>${esc(label)}<select class="input" data-cf="${k}">${options(list, st.cf[k] || "", null)}</select></label>`;
  return sel("outlet_id", t("common.outlet"), meta.outlets.map((o) => ({ value: o.id, label: o.name })))
    + sel("department_id", t("common.department"), meta.departments.map((d) => ({ value: d.id, label: t("department." + d.code) })))
    + sel("position_code", t("common.position"), meta.positions.map((p) => ({ value: p.code, label: t("position." + p.code) })))
    + sel("reviewer_type", t("common.reviewer_type"), meta.reviewer_types.map((r) => ({ value: r, label: t("reviewer." + r) })));
}

function hbars(items, total) {
  const max = Math.max(1, ...items.map((x) => x.n));
  return `<ul class="hbars">${items.map((x) => `<li><span class="hb-l">${esc(x.label)}</span>
    <span class="hb-t"><i style="width:${(x.n / max) * 100}%"></i></span><b>${x.n}${total ? ` <small class="muted">${Math.round((100 * x.n) / total)}%</small>` : ""}</b></li>`).join("")}</ul>`;
}

function contribution(el, d, cycleText) {
  const c = d.coverage, e = d.effectiveness, conf = d.confidence;
  const confN = Object.values(conf).reduce((a, b) => a + b, 0);
  const people = (list) => list.length ? `<ul class="plain cols2">${list.map((p) => `<li><a href="#/employee/${p.employee_id}">${esc(p.full_name)}</a></li>`).join("")}</ul>`
    : `<p class="muted">${esc(t("common.none_yet"))}</p>`;
  const sk = d.skills;
  el.innerHTML = `<p class="muted">${esc(t("cg.sub"))}</p>
    <div class="kpis">
      <div class="kpi"><span>${esc(t("cg.coverage"))}</span><b>${c.pct == null ? "–" : c.pct + "%"}</b><small>${esc(t("cg.coverage.pct", { pct: c.pct ?? 0, n: c.with_evidence, total: c.assessments }))}</small></div>
      <div class="kpi"><span>${esc(t("cg.eff.completed"))}</span><b>${e.completed}</b><small>${esc(t("cg.eff.started"))}: ${e.started} / ${e.plans}</small></div>
      <div class="kpi"><span>${esc(t("cg.eff.achieved"))}</span><b>${e.achieved}</b><small>${esc(t("cg.eff.sustained"))}: ${e.sustained}</small></div>
      <div class="kpi"><span>${esc(t("cg.mult"))}</span><b>${d.multiplication_n}</b><small>${esc(cycleText)}</small></div></div>
    <div class="grid2">
      <section class="card"><h2>8.1 ${esc(t("cg.coverage"))}</h2>
        <h3>${esc(t("cg.levels"))}</h3>${hbars(Object.entries(c.levels).map(([k, n]) => ({ label: t("evlevel." + k), n })))}
        <h3>${esc(t("cg.sources"))}</h3>${hbars(Object.entries(c.sources).sort((a, b) => b[1] - a[1]).map(([k, n]) => ({ label: t("v3.ev." + k), n })))}
        <p class="muted small">${esc(t("brs.note"))}</p></section>
      <section class="card"><h2>8.2 ${esc(t("cg.value"))}</h2>
        <p>${esc(t("cg.value.avg"))}: <b>${d.value_creation.avg == null ? "–" : d.value_creation.avg.toFixed(2)}</b> <small class="muted">(n=${d.value_creation.n})</small></p>
        <h3>${esc(t("cg.value.outcomes"))}</h3>${hbars(Object.entries(d.value_creation.outcomes).filter(([, n]) => n).sort((a, b) => b[1] - a[1]).map(([k, n]) => ({ label: t("valout." + k), n })))}
        <h3>${esc(t("cg.value.ev_outcomes"))}</h3>${hbars(Object.entries(d.value_creation.evidence_outcomes).sort((a, b) => b[1] - a[1]).map(([k, n]) => ({ label: t("evoutcome." + k), n })))}
        <p class="small">${esc(t("cg.value.plans", { n: d.value_creation.plans, d: d.value_creation.plans_done }))}</p>
        <p class="muted small">${esc(t("cg.value.unverified"))}</p></section>
      <section class="card"><h2>8.3 ${esc(t("cg.mult"))} <small class="muted">${esc(t("cg.n_people", { n: d.multiplication_n }))}</small></h2>
        <p class="muted small">${esc(t("cg.mult.note"))}</p>${people(d.multiplication)}</section>
      <section class="card"><h2>8.4 ${esc(t("cg.sustained"))} <small class="muted">${esc(t("cg.n_people", { n: d.sustained_n }))}</small></h2>
        <p class="muted small">${esc(t("cg.sustained.note"))}</p>${people(d.sustained)}</section>
      <section class="card"><h2>8.5 ${esc(t("cg.eff"))}</h2>
        ${hbars([["cg.eff.started", e.started], ["cg.eff.completed", e.completed], ["cg.eff.achieved", e.achieved], ["cg.eff.sustained", e.sustained]].map(([k, n]) => ({ label: t(k), n })), e.plans)}
        <h3>${esc(t("verify.status"))}</h3>${hbars(["NOT_STARTED", "NO_IMPROVEMENT", "PARTIAL", "ACHIEVED", "SUSTAINED"].map((k) => ({ label: t("verify." + k), n: e.verification[k] || 0 })))}
        <p class="muted small">${esc(t("verify.not_proof"))}</p></section>
      <section class="card"><h2>8.6 ${esc(t("cg.conf"))} <small class="muted">${esc(t("v3.conf.provisional"))}</small></h2>
        ${hbars(["HIGH", "MEDIUM", "LOW", "INSUFFICIENT"].map((k) => ({ label: t("v3.conf." + k), n: conf[k] })), confN)}
        ${d.needs_review.length ? `<h3>${esc(t("cg.conf.review"))}</h3>${people(d.needs_review)}` : ""}</section>
      <section class="card"><h2>${esc(t("cg.happy"))} <small class="muted">${esc(t("happy.purpose"))}</small></h2>
        <p class="muted small">${esc(t("cg.happy.note"))}</p>
        ${d.three_happiness.map((a) => `<h3>${esc(t("happy." + a.code))} <small class="muted">${a.n}</small></h3>
          ${hbars(a.components.map((x) => ({ label: t(`happy.${a.code}.${x.code}`), n: x.n })))}`).join("")}
        <p class="muted small">${esc(t("plan.not_scored"))}</p></section>
      <section class="card"><h2>${esc(t("cg.mm"))}</h2><p class="muted small">${esc(t("cg.mm.note"))}</p>
        ${d.master_many.length ? `<table class="tbl tbl-tight"><tbody>${d.master_many.map((r) => `<tr><td>${esc(r.bucket)}</td><td class="num"><b>${r.avg.toFixed(2)}</b></td><td class="num muted">n=${r.n}</td></tr>`).join("")}</tbody></table>` : `<p class="muted">${esc(t("common.none_yet"))}</p>`}
        ${sk ? `<h3>${esc(t("cg.skills"))}</h3>${sk.suppressed ? `<p class="muted">${esc(t("cg.skills.hidden", { m: 5 }))}</p>`
          : `<h4>${esc(t("cg.skills.core"))}</h4>${hbars(Object.entries(sk.core_progress).map(([k, n]) => ({ label: k === "NONE" ? t("h.not_answered") : t("v3.progress." + k), n })))}
             <h4>${esc(t("cg.skills.many"))}</h4>${hbars(Object.entries(sk.skill_progress).map(([k, n]) => ({ label: k === "NONE" ? t("h.not_answered") : t("v3.progress." + k), n })))}`}
          <p class="muted small">${esc(t("cg.skills.more"))} <a href="#/happy/heatmap">→</a></p>` : ""}</section>
    </div>`;
}

// ---------------------------------------------------------------- 1. distribution
function distribution(el, d, cycleText) {
  if (!d.total.n) { el.innerHTML = `<p class="card muted pad">${esc(t("common.none"))}</p>`; return; }
  const groups = d.groups.map((g) => Object.assign({}, g, { label: groupLabel(d.by, g) }));
  const pct = (b) => ((d.total.counts[b] / d.total.n) * 100).toFixed(0);
  el.innerHTML = `
    <div class="kpis">
      <div class="kpi"><span>${esc(t("common.assessed"))}</span><b>${d.total.n}</b><small>${esc(cycleText)}</small></div>
      ${["CORE_TALENT", "POTENTIAL_STOCK", "HIGH_RISK_TALENT", "MISMATCH_TALENT"].map((b) =>
        `<div class="kpi kpi-${boxTone(b)}"><span>${esc(t("box." + b))}</span><b>${d.total.counts[b]}</b><small>${pct(b)}%</small></div>`).join("")}
    </div>
    <div class="grid2 grid-wide">
      <section class="card"><h2>${esc(t("dash.distribution"))} · ${esc(t("common." + d.by))}</h2>
        <p class="muted small">${esc(t("dist.subtitle"))}</p>${stackedBars(groups, BOX_ORDER)}</section>
      <section class="card"><h2>${esc(t("report.nine_box"))} · ${esc(t("common.organisation"))}</h2>${nineBoxGrid(null, d.total.counts)}</section>
    </div>
    <section class="card"><div class="tscroll"><table class="tbl tbl-c">
      <thead><tr><th>${esc(t("common." + d.by))}</th>${BOX_ORDER.map((b) => `<th class="num rot"><span>${esc(t("box." + b))}</span></th>`).join("")}<th class="num">${esc(t("common.total"))}</th></tr></thead>
      <tbody>${groups.map((g) => `<tr><td>${esc(g.label)}</td>${BOX_ORDER.map((b) => `<td class="num">${g.counts[b] || "<span class=muted>·</span>"}</td>`).join("")}<td class="num"><b>${g.n}</b></td></tr>`).join("")}</tbody>
    </table></div></section>`;
}

// ---------------------------------------------------------------- 2. culture heat map
function culture(el, d) {
  if (!d.org.n) { el.innerHTML = `<p class="card muted pad">${esc(t("common.none"))}</p>`; return; }
  const other = d.all_dimensions.filter((x) => !d.dimensions.includes(x));
  const head = (dims) => `<tr><th>${esc(t("common." + d.by))}</th>${dims.map((x) => `<th class="num">${esc(t("dim." + x + (x === "NVC" ? ".short" : "")))}</th>`).join("")}<th class="num">n</th></tr>`;
  const row = (label, g, dims, cls = "") => `<tr class="${cls}"><td>${esc(label)}</td>${dims.map((x) =>
    `<td class="hm" ${heat(g.scores[x])}>${fmt(g.scores[x])}</td>`).join("")}<td class="num muted">${g.n}</td></tr>`;
  const table = (dims) => `<div class="tscroll"><table class="tbl heatmap"><thead>${head(dims)}</thead><tbody>
      ${row(t("common.organisation"), d.org, dims, "org")}
      ${d.groups.map((g) => row(groupLabel(d.by, g), g, dims)).join("")}</tbody></table></div>`;
  el.innerHTML = `<section class="card"><h2>${esc(t("dash.culture"))}</h2><p class="muted small">${esc(t("culture.subtitle"))}</p>
      ${table(d.dimensions)}
      ${heatLegend()}</section>
    <section class="card"><h2>${esc(t("culture.more"))}</h2>${table(other)}</section>`;
}

// ---------------------------------------------------------------- 3. pipeline
async function loadScope() {
  if (!scopeEmployees) scopeEmployees = await get("/api/employees");
  return scopeEmployees;
}

async function pipeline(el, d, ctx, main) {
  const { meta, me } = ctx;
  el.innerHTML = `
    <section class="card"><h2>${esc(t("dash.pipeline"))}</h2><p class="muted small">${esc(t("pipeline.subtitle"))}</p>
      <div class="tscroll"><table class="tbl matrix"><thead><tr><th>${esc(t("pipeline.target_role"))}</th>
        ${d.readiness.map((r) => `<th class="num">${esc(t("readiness." + r))}</th>`).join("")}<th class="num">${esc(t("common.total"))}</th></tr></thead>
        <tbody>${d.roles.map((r) => {
          const tot = d.readiness.reduce((a, x) => a + d.matrix[r][x], 0);
          const cell = (x) => d.matrix[r][x] ? `<b>${d.matrix[r][x]}</b><span class="pm-names">${d.names[r][x].map((p) =>
            `<a href="#/employee/${p.id}">${esc(p.name)}</a>`).join("")}</span>` : "<span class=muted>·</span>";
          return `<tr><td>${esc(t("prole." + r))}</td>${d.readiness.map((x) => `<td class="num pm pm-${x}">${cell(x)}</td>`).join("")}<td class="num"><b>${tot}</b></td></tr>`;
        }).join("")}</tbody></table></div></section>
    ${me.can_manage_pipeline ? `<section class="card"><h2>${esc(t("pipeline.nominate"))}</h2><form id="nom" class="fgrid fgrid-4">
      <div class="field"><span>${esc(t("common.employee"))}</span><div id="nom_emp"></div></div>
      <label class="field"><span>${esc(t("pipeline.target_role"))}</span><select id="nom_role" class="input">${options(meta.pipeline_roles, "", (c) => t("prole." + c))}</select></label>
      <label class="field"><span>${esc(t("pipeline.readiness"))}</span><select id="nom_ready" class="input">${options(meta.readiness, "", (c) => t("readiness." + c))}</select></label>
      <div class="field" id="succ_wrap" hidden><span>${esc(t("pipeline.successor_for"))}</span><div id="nom_succ"></div></div>
      <div class="field field-btn"><button class="btn" type="submit">${esc(t("pipeline.nominate"))}</button></div></form></section>` : ""}
    <section class="card">${d.items.length ? `<div class="tscroll"><table class="tbl">
      <thead><tr><th>${esc(t("common.employee"))}</th><th>${esc(t("pipeline.target_role"))}</th><th>${esc(t("pipeline.readiness"))}</th>
      <th>${esc(t("pipeline.current_box"))}</th><th class="hide-sm">${esc(t("common.outlet"))}</th><th></th></tr></thead>
      <tbody>${d.items.map((p) => `<tr><td><a href="#/employee/${p.employee_id}">${esc(p.full_name)}</a><small class="sub">${esc(t("position." + p.position_code))}</small></td>
        <td>${esc(t("prole." + p.target_role))}${p.successor_for_name ? `<small class="sub">→ ${esc(p.successor_for_name)}</small>` : ""}</td>
        <td><span class="ready ready-${p.readiness}">${esc(t("readiness." + p.readiness))}</span></td>
        <td>${p.box_code ? boxChip(p.box_code) : `<span class="muted">${esc(t("common.not_assessed"))}</span>`}</td>
        <td class="hide-sm">${esc(p.outlet_name)}</td>
        <td>${me.can_manage_pipeline ? `<button class="btn-link" data-del="${p.id}">${esc(t("common.remove"))}</button>` : ""}</td></tr>`).join("")}
      </tbody></table></div>` : `<p class="muted pad">${esc(t("common.none"))}</p>`}</section>`;

  el.querySelectorAll("[data-del]").forEach((b) => b.onclick = async () => {
    try { await del("/api/pipeline/" + b.dataset.del); renderDashboard(main, ["pipeline"], ctx); } catch (e) { toast(errMsg(e), "err"); }
  });
  if (!me.can_manage_pipeline) return;
  const emps = (await loadScope()).filter((e) => e.id !== me.employee_id);
  const sel = { emp: null, succ: null };
  const sub = (e) => `${t("position." + e.position_code)} · ${e.outlet_name}`;
  combobox(el.querySelector("#nom_emp"), { items: emps, labelOf: (e) => e.full_name, subOf: sub, onChange: (e) => sel.emp = e });
  combobox(el.querySelector("#nom_succ"), { items: emps, labelOf: (e) => e.full_name, subOf: sub, onChange: (e) => sel.succ = e });
  const role = el.querySelector("#nom_role");
  role.onchange = () => { el.querySelector("#succ_wrap").hidden = role.value !== "SUCCESSOR"; };
  el.querySelector("#nom").onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      await post("/api/pipeline", { cycle_id: st.cycle, employee_id: sel.emp && sel.emp.id, target_role: role.value,
        readiness: el.querySelector("#nom_ready").value, successor_for_id: sel.succ && sel.succ.id });
      toast(t("pipeline.saved"));
      renderDashboard(main, ["pipeline"], ctx);
    } catch (e) { toast(errMsg(e), "err"); }
  };
}

// ---------------------------------------------------------------- 4. high risk
async function risk(el, d, ctx, main) {
  const { meta, me } = ctx;
  const flags = ["BELOW_ROLE_STANDARD", "LOW_MINDSET_HIGH_ABILITY", "HIGH_TURNOVER", "CULTURE_RISK", "SEVERE_CULTURE_RISK"];
  el.innerHTML = `
    <div class="kpis">${flags.map((f) => `<div class="kpi kpi-${f === "CULTURE_RISK" ? "r1" : "r2"}"><span>${esc(t("flag." + f))}</span><b>${d.summary[f]}</b>
      <small>${esc(t("common.n_assessed", { n: d.assessed }))}</small></div>`).join("")}</div>
    ${me.can_manage_pipeline ? `<section class="card"><h2>${esc(t("turnover.update"))}</h2><form id="tr" class="fgrid fgrid-4">
      <div class="field span2"><span>${esc(t("common.employee"))}</span><div id="tr_emp"></div></div>
      <label class="field"><span>${esc(t("turnover.title"))}</span><select id="tr_lvl" class="input">${options(meta.turnover_levels, "", (c) => t("turnover." + c))}</select></label>
      <div class="field field-btn"><button class="btn" type="submit">${esc(t("common.save"))}</button></div></form></section>` : ""}
    <section class="card"><h2>${esc(t("dash.risk"))}</h2><p class="muted small">${esc(t("riskdash.subtitle"))}</p>
      ${d.people.length ? `<div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("common.employee"))}</th><th>${esc(t("riskdash.flags"))}</th>
        <th>${esc(t("report.nine_box"))}</th><th class="num">${esc(t("talent.mindset"))}</th><th class="num">${esc(t("talent.passion"))}</th><th class="num">${esc(t("talent.ability"))}</th>
        <th>${esc(t("turnover.title"))}</th><th class="hide-sm">${esc(t("common.outlet"))}</th></tr></thead><tbody>
        ${d.people.map((p) => `<tr><td><a href="#/employee/${p.employee_id}">${esc(p.full_name)}</a><small class="sub">${esc(t("position." + p.position_code))}</small></td>
          <td>${p.flags.map((f) => `<span class="flag flag-${f.toLowerCase()}">${esc(t("flag." + f))}</span>`).join(" ")}</td>
          <td>${p.box_code ? boxChip(p.box_code) : "–"}</td><td class="num${p.role_standard && p.role_standard.mindset_ok === false ? " below" : ""}">${fmt(p.mindset)}</td>
          <td class="num${p.role_standard && p.role_standard.passion_ok === false ? " below" : ""}">${fmt(p.passion)}</td><td class="num">${fmt(p.ability)}</td>
          <td>${p.turnover_risk ? `<span class="tr tr-${p.turnover_risk.toLowerCase()}">${esc(t("turnover." + p.turnover_risk))}</span>` : "–"}</td>
          <td class="hide-sm">${esc(p.outlet_name)}</td></tr>`).join("")}</tbody></table></div>` : `<p class="muted pad">${esc(t("common.none"))}</p>`}
    </section>`;
  if (!me.can_manage_pipeline) return;
  const emps = (await loadScope()).filter((e) => e.id !== me.employee_id);
  let pick = null;
  combobox(el.querySelector("#tr_emp"), { items: emps, labelOf: (e) => e.full_name,
    subOf: (e) => `${t("position." + e.position_code)} · ${e.outlet_name}`, onChange: (e) => pick = e });
  el.querySelector("#tr").onsubmit = async (ev) => {
    ev.preventDefault();
    try {
      await post("/api/turnover-risk", { cycle_id: st.cycle, employee_id: pick && pick.id, level: el.querySelector("#tr_lvl").value });
      toast(t("turnover.saved"));
      renderDashboard(main, ["risk"], ctx);
    } catch (e) { toast(errMsg(e), "err"); }
  };
}

// ---------------------------------------------------------------- 5. trends
function trend(el, d) {
  if (!d.series.length) { el.innerHTML = `<p class="card muted pad">${esc(t("common.none"))}</p>`; return; }
  const x = d.series.map((s) => s.bucket);
  const scores = lineChart(["mindset", "passion", "ability"].map((k) => ({ key: k, label: t("talent." + k), values: d.series.map((s) => s[k]) })), x, { min: 2, max: 5 });
  const cult = lineChart(d.dimensions.map((k) => ({ key: k, label: t("dim." + k + (k === "NVC" ? ".short" : "")), values: d.series.map((s) => s.culture[k]) })), x,
    { min: 2, max: 5, refLines: [3, 4.2] });
  const mix = stackedBars(d.series.map((s) => ({ key: s.bucket, label: s.bucket, counts: s.boxes })), BOX_ORDER);
  const moves = d.series.slice(1);
  el.innerHTML = `
    <div class="grid2 grid-wide">
      <section class="card"><h2>${esc(t("trend.scores"))}</h2>${scores}</section>
      <section class="card"><h2>${esc(t("trend.culture"))}</h2>${cult}</section>
      <section class="card"><h2>${esc(t("trend.boxes"))}</h2>${mix}</section>
      <section class="card"><h2>${esc(t("trend.movement"))}</h2><p class="muted small">${esc(t("trend.movement.sub"))}</p>
        ${moves.length ? `<div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("trend.period"))}</th>
          <th class="num">↑ ${esc(t("movement.UP"))}</th><th class="num">= ${esc(t("movement.SAME"))}</th><th class="num">↓ ${esc(t("movement.DOWN"))}</th>
          <th class="hide-sm">${esc(t("trend.transitions"))}</th></tr></thead><tbody>
          ${moves.map((s) => `<tr><td class="nowrap">${esc(s.bucket)}</td><td class="num up">${s.movement.UP}</td><td class="num">${s.movement.SAME}</td>
            <td class="num down">${s.movement.DOWN}</td>
            <td class="hide-sm small">${s.transitions.slice(0, 3).map((m) => `${esc(t("box." + m.from))} → ${esc(t("box." + m.to))} (${m.n})`).join("<br>")}</td></tr>`).join("")}
          </tbody></table></div>` : `<p class="muted">${esc(t("common.none"))}</p>`}</section>
    </div>`;
}
