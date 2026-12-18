// Employee profile: official score history, Nine Box movement and all visible assessments.
import { t } from "../i18n.js?v=ae94c159d58f";
import { get } from "../api.js?v=ae94c159d58f";
import { esc, fmt, boxChip, cycleLabel, posLabel, levelChip, levelOf, bandChip, fmtOr, compLabel } from "../ui.js?v=ae94c159d58f";
import { evidenceLine } from "./assessments.js?v=ae94c159d58f";
import { growthPanel } from "./happiness.js?v=ae94c159d58f";
import { orgPanel } from "./org.js?v=ae94c159d58f";
import { lineChart } from "../charts.js?v=ae94c159d58f";

export async function renderProfile(main, [id], ctx) {
  const [e, list, ts] = await Promise.all([get("/api/employees/" + id), get("/api/assessments?employee_id=" + id),
    get(`/api/employees/${id}/360`).catch(() => null)]);
  const C = e.contribution || {};
  const x = e.trend.map((s) => s.bucket);
  const latest = e.trend[e.trend.length - 1];
  const rsGroup = ctx.meta.role_standard.group[e.position_code];
  const rsMin = rsGroup ? ctx.meta.role_standard.min[rsGroup] : null;
  const below = (k) => rsMin != null && (k === "mindset" || k === "passion") && latest && latest[k] != null && latest[k] < rsMin;
  main.innerHTML = `<div class="page-head"><div><h1>${esc(e.full_name)}</h1>
      <p class="meta-line">${esc(e.employee_no)} · ${esc(posLabel(e))} · ${esc(e.outlet_name)} · ${esc(t("department." + e.department_code))} · ${esc(t("country." + e.country_code))}</p>
      <p class="muted">${e.manager_name ? esc(t("common.manager")) + ": " + esc(e.manager_name) + " · " : ""}${e.hire_date ? esc(t("common.hire_date")) + ": " + esc(e.hire_date) : ""}</p></div>
      <div class="head-r">${latest ? boxChip(Object.keys(latest.boxes).find((b) => latest.boxes[b])) : ""}
      <a class="btn" href="#/360/${e.id}">${esc(t("ts.view"))}</a></div></div>
    <h2 class="group-h">${esc(t("pf.growth_title"))}</h2>
    <h2 class="panel-h"><span class="step step-h">1</span>${esc(t("pf.p1"))} <small class="muted">${esc(t("layer.1.note"))}</small></h2>
    ${latest ? `<div class="kpis">${["mindset", "passion", "ability"].map((k) => `<div class="kpi${below(k) ? " kpi-warn" : ""}"><span>${esc(t("talent." + k))}</span>
      <b>${fmt(latest[k])}</b><small>${bandChip(latest[k])} ${esc(latest.bucket)}</small>
      ${below(k) ? `<small class="warn-text">${esc(t("flag.BELOW_ROLE_STANDARD"))} (≥ ${rsMin.toFixed(1)})</small>` : ""}</div>`).join("")}
      <div class="kpi"><span>${esc(t("report.nine_box"))}</span><b class="kpi-chip">${boxChip(Object.keys(latest.boxes).find((b) => latest.boxes[b]))}</b><small>${esc(latest.bucket)}</small></div>
      ${confKpi(C.talent)}</div>` : ""}
    <div class="grid2 grid-wide">
      <section class="card"><h2>${esc(t("profile.trend"))}</h2>
        ${e.trend.length ? lineChart(["mindset", "passion", "ability"].map((k) => ({ key: k, label: t("talent." + k), values: e.trend.map((s) => s[k]) })), x, { min: 1, max: 5 })
          : `<p class="muted">${esc(t("common.none"))}</p>`}</section>
      <section class="card"><h2>${esc(t("report.nine_box"))}</h2>
        ${e.trend.length ? `<ol class="timeline">${e.trend.slice().reverse().map((s) => {
          const b = Object.keys(s.boxes).find((k) => s.boxes[k]);
          return `<li><span class="nowrap">${esc(s.bucket)}</span>${boxChip(b)}</li>`;
        }).join("")}</ol>` : `<p class="muted">${esc(t("common.none"))}</p>`}
        ${e.pipeline.length ? `<h3>${esc(t("profile.pipeline"))}</h3><ul class="plain">${e.pipeline.map((p) =>
          `<li>${esc(cycleLabel(p))}: ${esc(t("prole." + p.target_role))} · ${esc(t("readiness." + p.readiness))}</li>`).join("")}</ul>` : ""}
      </section>
    </div>
    <h2 class="panel-h"><span class="step step-h">2</span>${esc(t("pf.p2"))}</h2>
    ${capabilityPanel(C, e)}
    ${rolePanel(e)}
    ${evidencePanel(C)}
    ${devProgress(C)}
    <h2 class="panel-h"><span class="step step-h">3</span>${esc(t("pf.p3"))} <small class="muted">${esc(t("happy.purpose"))}</small></h2>
    ${contributionPanel(C)}
    <h2 class="panel-h"><span class="step step-h">4</span>${esc(t("pf.p4"))} <small class="muted">${esc(t("h.section").replace(/^3\.0\s*/, ""))}</small></h2>
    ${growthPanel(e.growth, e.growth_visible)}
    ${compare360(ts, e)}
    ${orgPanel(e.org)}
    <section class="card"><h2>${esc(t("profile.assessments"))}</h2>
      ${list.length ? `<div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("common.cycle"))}</th><th>${esc(t("common.reviewer_type"))}</th>
        <th class="hide-sm">${esc(t("common.reviewer"))}</th><th class="num">${esc(t("talent.mindset"))}</th><th class="num">${esc(t("talent.passion"))}</th>
        <th class="num">${esc(t("talent.ability"))}</th><th>${esc(t("report.nine_box"))}</th></tr></thead><tbody>
        ${list.map((a) => `<tr><td class="nowrap"><a href="#/assessment/${a.id}">${a.year} ${esc(a.period)}</a></td><td>${esc(t("reviewer." + a.reviewer_type))}</td>
          <td class="hide-sm">${a.reviewer_name ? esc(a.reviewer_name) : `<i class="muted">${esc(t("common.anonymous"))}</i>`}</td>
          <td class="num">${fmt(a.mindset)}</td><td class="num">${fmt(a.passion)}</td><td class="num">${fmt(a.ability)}</td><td>${boxChip(a.box_code)}</td></tr>`).join("")}
        </tbody></table></div>` : `<p class="muted">${esc(t("list.empty"))}</p>`}</section>`;
}

// ---------------------------------------------------------------- V3.1 / V3.2 panels
function confKpi(tal) {
  const c = tal && tal.confidence;
  if (!c) return "";
  return `<div class="kpi${c.needs_review ? " kpi-warn" : ""}"><span>${esc(t("v3.conf.title"))}</span><b class="conf conf-${(c.level || "").toLowerCase()}">${esc(t("v3.conf." + c.level))}</b>
    <small>${esc(t("v3.conf.provisional"))}</small>${c.needs_review ? `<small class="warn-text">${esc(t("v3.conf.review"))}</small>` : ""}
    ${Object.keys(c.factors || {}).length ? `<details class="conf-f"><summary>${esc(t("common.details"))}</summary><ul>${Object.entries(c.factors).map(([k, v]) =>
      `<li>${esc(t("v3.conf.f." + k))}: <b>${v == null ? "–" : Math.round(v * 100) + "%"}</b></li>`).join("")}</ul></details>` : ""}</div>`;
}

function capabilityPanel(C, e) {
  const cap = C.capability;
  if (!cap) return `<section class="card"><p class="muted">${esc(t("pf.no_result"))}</p></section>`;
  const K = ["VALUE_CREATION", "MASTER_MANY", "PEOPLE_DEV", "SYSTEM_IMPROVEMENT", "CULTURE_INFLUENCE"];
  return `<section class="card"><div class="kpis">
      <div class="kpi"><span>${esc(t("score.value_creation"))}</span><b>${fmtOr(cap.value_creation)}</b><small>${esc(t("score.value_creation.note"))}</small></div>
      <div class="kpi"><span>${esc(t("score.master_many"))}</span><b>${fmtOr(cap.master_many)}</b><small>${esc(t("score.master_many.note"))}</small></div>
      <div class="kpi"><span>${esc(t("pf.strengths"))}</span><b class="kpi-txt">${esc(compLabel(cap.strength))}</b></div>
      <div class="kpi"><span>${esc(t("pf.dev_priority"))}</span><b class="kpi-txt">${esc(compLabel(cap.development))}</b></div></div>
    <h3>${esc(t("pf.core_caps"))}</h3>
    <ul class="bars">${K.map((k) => { const v = cap.key[k]; return `<li><span class="bars-l">${esc(t("keycomp." + k))}</span>
      <span class="bars-t"><span class="bars-f lvl-bg-${(levelOf(v) || "none").toLowerCase()}" style="width:${v == null ? 0 : (v / 5) * 100}%"></span></span>
      <span class="bars-v">${fmtOr(v)}</span></li>`; }).join("")}</ul>
    <p class="muted small">${esc(t("report.version_calc", { v: cap.questionnaire_version, items: cap.master_many == null ? "A1–A8" : "A1–A10" }))}</p></section>`;
}

function evidencePanel(C) {
  const ev = C.evidence || [];
  return `<section class="card"><h2>${esc(t("pf.evidence"))}</h2><p class="muted small">${esc(t("pf.evidence_note"))}</p>
    ${ev.length ? `<ul class="ev-list">${ev.map((x) => `<li><span class="nowrap muted">${esc(x.year + " " + x.period)} · ${esc(t("reviewer." + x.reviewer_type))}</span>
      <span class="qc">${esc(x.question_code)}</span>${evidenceLine({ level: x.evidence_level, action: x.evidence_action, outcome: x.evidence_outcome, type: x.evidence_type, note: x.evidence_note })}</li>`).join("")}</ul>`
      : `<p class="muted">${esc(t("pf.no_evidence"))}</p>`}</section>`;
}

function devProgress(C) {
  const ps = C.plans || [];
  return `<section class="card"><h2>${esc(t("pf.dev_progress"))}</h2>
    ${ps.length ? `<div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("common.cycle"))}</th><th>${esc(t("v3.dev.area"))}</th>
      <th>${esc(t("plan.q3"))}</th><th>${esc(t("plan.q5"))}</th><th class="num">${esc(t("pf.score_then_now"))}</th><th>${esc(t("verify.status"))}</th></tr></thead><tbody>
      ${ps.map((p) => `<tr><td class="nowrap">${esc(p.year + " " + t("period." + p.period))}</td><td>${esc(compLabel(p.development_area))}</td>
        <td>${esc(p.action)}</td><td>${esc(t("v3.progress." + p.progress))}</td>
        <td class="num nowrap">${fmtOr(p.score_then)} → ${fmtOr(p.score_now)}</td>
        <td>${p.verification ? `<span class="chip tone-${{ SUSTAINED: "g3", ACHIEVED: "g2", PARTIAL: "n1", NO_IMPROVEMENT: "r1", NOT_STARTED: "n0" }[p.verification]}">${esc(t("verify." + p.verification))}</span>
          ${p.verification_note ? `<small class="sub">${esc(p.verification_note)}</small>` : ""}` : "–"}</td></tr>`).join("")}</tbody></table></div>
      <p class="muted small">${esc(t("verify.not_proof"))}</p>` : `<p class="muted">${esc(t("pf.no_plans"))}</p>`}</section>`;
}

function contributionPanel(C) {
  const ps = (C.plans || []).filter((p) => p.contribution_area);
  return `<section class="card">${ps.length ? `<div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("common.cycle"))}</th>
      <th>${esc(t("plan.q1"))}</th><th>${esc(t("plan.q2"))}</th><th>${esc(t("plan.q3"))}</th><th>${esc(t("plan.q5"))}</th></tr></thead><tbody>
      ${ps.map((p) => `<tr><td class="nowrap">${esc(p.year + " " + t("period." + p.period))}</td><td><span class="chip tone-n1">${esc(t("happy." + p.contribution_area))}</span></td>
        <td>${p.contribution_component ? esc(t(`happy.${p.contribution_area}.${p.contribution_component}`)) : "–"}</td>
        <td>${esc(p.action)}</td><td>${esc(t("v3.progress." + p.progress))}</td></tr>`).join("")}</tbody></table></div>
      <p class="muted small">${esc(t("plan.not_scored"))}</p>` : `<p class="muted">${esc(t("pf.no_plans"))}</p>`}</section>`;
}

// ---------------------------------------------------------------- 2.0 Role Effectiveness (separate from talent)
function rolePanel(e) {
  if (!e.role_set) return "";
  const h = e.role_effectiveness, last = h[h.length - 1];
  return `<h2 class="panel-h"><span class="step step-h">2.0</span>${esc(t("layer.2"))} · ${esc(t("roleset." + e.role_set))}
      <small class="muted">${esc(t("layer.2.note"))}</small></h2>
    <section class="card">${last ? `<div class="kpis"><div class="kpi"><span>${esc(t("roleset." + last.role_set))}</span>
        <b>${fmt(last.score)}</b><small>${last.score != null ? levelChip(last.level) : ""} ${esc(cycleLabel(last))}</small></div></div>
      ${h.length > 1 ? lineChart([{ key: "role", label: t("layer.2"), values: h.map((r) => r.score) }], h.map((r) => `${r.year} ${r.period}`), { min: 1, max: 5 }) : ""}`
      : `<p class="muted">${esc(t("rolefx.none"))}</p>`}</section>`;
}

// ---------------------------------------------------------------- 360 comparison + alignment (Amendments 3 and 4)
const G360 = ["SELF", "MANAGER", "PEER", "DIRECT_REPORT"];
function compare360(d, e) {
  const head = `<h2 class="panel-h">${esc(t("cmp.title"))} <a class="small" href="#/360/${e.id}">${esc(t("ts.view"))} →</a></h2>`;
  if (!d || !d.cycle_id || !d.talent || !d.talent.length) return `${head}<section class="card"><p class="muted">${esc(t("cmp.none"))}</p></section>`;
  const cyc = d.cycles.find((c) => c.id === d.cycle_id);
  const bar = (label, v, cls) => `<div class="cbar ${cls}"><span class="cl">${esc(label)}</span>
      <span class="ct"><i style="width:${v == null ? 0 : (v / 5) * 100}%"></i></span><b>${v == null ? "–" : fmt(v)}</b></div>`;
  const dims = d.talent.map((it) => {
    const flags = [...it.blind_spot.map((g) => ["blind", g]), ...it.hidden_strength.map((g) => ["hidden", g])];
    return `<div class="cmp-dim"><h3>${esc(t("talent." + it.code))}</h3>
      ${G360.map((g) => bar(t("reviewer." + g), it.groups[g].avg, "g-" + g.toLowerCase())).join("")}
      ${bar(t("cmp.org"), d.org_avg[it.code], "g-org")}
      ${flags.map(([k, g]) => `<p class="cmp-flag cmp-${k}"><b>${esc(t(k === "blind" ? "cmp.blind" : "cmp.hidden"))}</b>
        ${esc(t("cmp.gap", { self: fmt(it.groups.SELF.avg), group: t("reviewer." + g), v: fmt(it.groups[g].avg), gap: fmt(Math.abs(it.gaps[g])) }))}</p>`).join("")}
    </div>`;
  }).join("");
  const pairs = d.pairwise.map((p) => `<tr><td>${esc(t("reviewer." + p.a))} ↔ ${esc(t("reviewer." + p.b))}</td>
      <td class="num">${p.score == null ? "–" : p.score + "%"}</td>
      <td>${p.band ? `<span class="al al-${p.band.toLowerCase()}">${esc(t("cmp.align." + p.band))}</span>` : `<span class="muted">${esc(t("cmp.no_pair"))}</span>`}</td>
      <td class="num muted hide-sm">${p.items || ""}</td></tr>`).join("");
  return `${head}<section class="card"><p class="muted small">${esc(cycleLabel(cyc))} · ${esc(t("cmp.sub", { gap: fmt(d.settings.gap_threshold) }))}</p>
      <div class="cmp-grid">${dims}</div>
      <h3>${esc(t("cmp.alignment"))}</h3><p class="muted small">${esc(t("cmp.alignment_sub"))}</p>
      <div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("cmp.pair"))}</th><th class="num">${esc(t("cmp.align_pct"))}</th>
        <th>${esc(t("cmp.level"))}</th><th class="num hide-sm">${esc(t("cmp.items"))}</th></tr></thead><tbody>${pairs}</tbody></table></div>
    </section>`;
}
