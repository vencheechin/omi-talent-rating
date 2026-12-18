// Assessment list and single assessment report.
import { t, has } from "../i18n.js?v=ae94c159d58f";
import { get, onSessionChange } from "../api.js?v=ae94c159d58f";
import { esc, fmt, boxChip, levelChip, options, cycleLabel, nineBoxGrid, levelOf, bandChip, fmtOr, compLabel } from "../ui.js?v=ae94c159d58f";
import { growthPanel } from "./happiness.js?v=ae94c159d58f";

let filterCycle = "";
onSessionChange(() => { filterCycle = ""; });

export async function renderList(main, _p, ctx) {
  const { meta } = ctx;
  main.innerHTML = `<div class="page-head"><h1>${esc(t("list.title"))}</h1>
    <div class="filters"><label>${esc(t("common.cycle"))}
      <select id="cyc" class="input">${options(meta.cycles.map((c) => ({ value: c.id, label: cycleLabel(c) })), filterCycle, null, { placeholder: false })}</select></label>
      </div></div>
    <div id="tbl" class="card"><p class="muted pad">${esc(t("common.loading"))}</p></div>`;
  const sel = main.querySelector("#cyc");
  sel.insertAdjacentHTML("afterbegin", `<option value="">${esc(t("list.all_cycles"))}</option>`);
  sel.value = filterCycle;
  sel.onchange = () => { filterCycle = sel.value; load(); };
  async function load() {
    const data = await get("/api/assessments?limit=300" + (filterCycle ? "&cycle_id=" + filterCycle : ""));
    const el = main.querySelector("#tbl");
    if (!data.length) { el.innerHTML = `<p class="muted pad">${esc(t("list.empty"))}</p>`; return; }
    el.innerHTML = `<div class="tscroll"><table class="tbl">
      <thead><tr><th>${esc(t("common.employee"))}</th><th>${esc(t("common.cycle"))}</th><th>${esc(t("common.reviewer_type"))}</th>
      <th class="hide-sm">${esc(t("common.reviewer"))}</th><th class="hide-sm">${esc(t("common.outlet"))}</th>
      <th class="num">${esc(t("talent.mindset"))}</th><th class="num">${esc(t("talent.passion"))}</th><th class="num">${esc(t("talent.ability"))}</th>
      <th>${esc(t("report.nine_box"))}</th></tr></thead><tbody>
      ${data.map((a) => `<tr class="click" data-href="#/assessment/${a.id}">
        <td><a href="#/assessment/${a.id}">${esc(a.employee_name)}</a><small class="sub">${esc(t("position." + a.position_code))}</small></td>
        <td class="nowrap">${a.year} ${esc(a.period)}</td><td>${esc(t("reviewer." + a.reviewer_type))}</td>
        <td class="hide-sm">${a.reviewer_name ? esc(a.reviewer_name) : `<i class="muted">${esc(t("common.anonymous"))}</i>`}</td>
        <td class="hide-sm">${esc(a.outlet_name)}</td>
        <td class="num">${fmt(a.mindset)}</td><td class="num">${fmt(a.passion)}</td><td class="num">${fmt(a.ability)}</td>
        <td>${boxChip(a.box_code)}</td></tr>`).join("")}
      </tbody></table></div>`;
    el.querySelectorAll("tr.click").forEach((tr) => tr.onclick = (e) => {
      if (!e.target.closest("a")) location.hash = tr.dataset.href;
    });
  }
  await load();
}

export function scoreTiles(talent) {
  const tile = (k) => {
    const v = talent ? talent[k] : null;
    return `<div class="tile"><span class="tile-k">${esc(t("talent." + k))}</span>
      <span class="tile-sub">${esc(t("talent." + k + ".sub"))}</span>
      <span class="tile-v">${fmtOr(v)}</span>${bandChip(v)}</div>`;
  };
  return `<div class="tiles">${tile("mindset")}${tile("passion")}${tile("ability")}</div>`;
}

// V3.1 competency indicators beside the talent scores (not extra Nine-Box inputs)
export function capabilityTiles(talent) {
  if (!talent || (talent.value_creation == null && talent.master_many == null)) return "";
  const tile = (k, v) => `<div class="tile tile-cap"><span class="tile-k">${esc(t("score." + k))}</span>
      <span class="tile-sub">${esc(t("score." + k + ".note"))}</span><span class="tile-v">${fmtOr(v)}</span>${bandChip(v)}</div>`;
  return `<div class="tiles tiles-2">${tile("value_creation", talent.value_creation)}${talent.master_many != null ? tile("master_many", talent.master_many) : ""}</div>`;
}

// V3.2 structured evidence, shown apart from the rating
export function evidenceLine(ev) {
  if (!ev) return "";
  const parts = [ev.level && `<span class="brs-l brs-${ev.level.toLowerCase()}">${esc(t("evlevel." + ev.level))}</span>`,
    ev.action && esc(t("evaction." + ev.action)), ev.outcome && esc(t("evoutcome." + ev.outcome)),
    ev.type && `<span class="muted">${esc(t("v3.ev." + ev.type))}</span>`, ev.note && `<i>“${esc(ev.note)}”</i>`].filter(Boolean);
  return parts.length ? `<div class="ev-line">${parts.join(" · ")}</div>` : "";
}

// Section 1.4 Communication: own score + risk flag, kept apart from Mindset / Passion / Ability
export function commTile(c) {
  if (!c) return "";
  return `<div class="role-block"><h3 class="role-h">${esc(t("comm.title"))}</h3>
    <div class="tiles"><div class="tile tile-role"><span class="tile-k">${esc(t("comm.tile"))}</span>
      <span class="tile-sub">${esc(t("comm.sub"))}</span>
      <span class="tile-v">${fmtOr(c.score)}</span>${bandChip(c.score)}</div></div>
    ${c.risk ? `<p class="risk-line">⚠ ${esc(t("comm.risk"))} · ${c.flagged.join(", ")}</p>` : `<p class="muted small">${esc(t("comm.ok"))}</p>`}
    <p class="muted small">${esc(t("comm.short"))}</p></div>`;
}

// Section 2.0 score, shown as a tile like Mindset / Passion / Ability but kept apart from them
export function roleTile(role) {
  if (!role) return "";
  return `<div class="role-block"><h3 class="role-h">2.0 ${esc(t("layer.2"))}</h3>
    <div class="tiles"><div class="tile tile-role"><span class="tile-k">${esc(t("layer.2.tile"))}</span>
      <span class="tile-sub">${esc(t("roleset." + role.role_set))}</span>
      <span class="tile-v">${fmtOr(role.score)}</span>${bandChip(role.score)}</div></div>
    <p class="muted small">${esc(t("layer.2.short"))}</p></div>`;
}

export function cultureBars(culture) {
  const dims = ["ALTRUISM", "GRATITUDE", "GROWTH_MINDSET", "NVC", "LONG_TERM_THINKING", "CULTURE_INFLUENCE",
    "OWNERSHIP", "VALUE_CREATION", "TALENT_DEVELOPMENT"];
  return `<ul class="bars">${dims.filter((d) => d in culture).map((d) => {
    const v = culture[d];
    const w = v == null ? 0 : (v / 5) * 100;
    return `<li><span class="bars-l">${esc(t("dim." + d))}</span>
      <span class="bars-t"><span class="bars-f lvl-bg-${(levelOf(v) || "none").toLowerCase()}" style="width:${w}%"></span>
      <i class="tick" style="left:${(3 / 5) * 100}%"></i><i class="tick" style="left:${(4.2 / 5) * 100}%"></i></span>
      <span class="bars-v">${fmtOr(v)}</span></li>`;
  }).join("")}</ul>`;
}

export function roleStandard(rs) {
  if (!rs) return "";
  const row = (k, ok, v) => `<li class="${ok === false ? "rs-no" : ok ? "rs-ok" : ""}">${esc(t("talent." + k))}: <b>${fmt(v)}</b>
    ${ok === false ? "✕" : ok ? "✓" : "–"}</li>`;
  return `<div class="gate ${rs.meets === false ? "gate-no" : "gate-ok"}"><b>${esc(t("rs.title"))}</b>
    <p>${esc(t("rs.rule", { group: t("rs.group." + rs.group), min: rs.min.toFixed(1) }))}</p>
    <ul class="rs-list">${row("mindset", rs.mindset_ok, rs._m)}${row("passion", rs.passion_ok, rs._p)}</ul>
    <p>${esc(t(rs.meets === false ? "rs.below" : rs.meets ? "rs.meets" : "rs.unknown"))}</p></div>`;
}

export function gateAndRisk(nb) {
  const reasons = (nb.core_gate_fail_reasons || []);
  const risk = (nb.culture_risk_reasons || nb.reasons || []);
  const riskText = (r) => {
    const m = r.match(/^(SEVERE_ITEM|LOW_ITEM|LOW_DIM)_(.+)$/);
    if (!m) return r;
    return t("risk." + m[1], { q: m[2], dim: t("dim." + m[2]) });
  };
  return `<div class="gate ${reasons.length ? "gate-no" : "gate-ok"}"><b>${esc(t("gate.title"))}</b>
      <p>${esc(reasons.length ? t("gate.failed") : t("gate.passed"))}</p>
      ${reasons.length ? `<ul>${reasons.map((r) => `<li>${esc(t("gate." + r))}</li>`).join("")}</ul>` : ""}</div>
    <div class="gate ${risk.length ? "gate-warn" : "gate-ok"}"><b>${esc(t("risk.title"))}</b>
      ${risk.length ? `<ul>${risk.map((r) => `<li>${esc(riskText(r))}</li>`).join("")}</ul>` : `<p>${esc(t("risk.none"))}</p>`}</div>`;
}

export async function renderReport(main, [id], ctx) {
  const a = await get("/api/assessments/" + id);
  // Answers given with an earlier question set are shown with that set's structure and wording
  const arch = (ctx.meta.archive || {})[a.questionnaire_version];
  const sections = (arch ? Object.entries(arch).map(([code, questions]) => ({ code, questions }))
    .concat(ctx.meta.sections.filter((s) => !(s.code in arch))) : ctx.meta.sections)
    .filter((s) => s.questions.some((q) => q in a.responses));
  const qText = (q) => arch && has(`qv.${a.questionnaire_version}.${q}`) ? t(`qv.${a.questionnaire_version}.${q}`) : t("q." + q);
  main.innerHTML = `<div class="page-head"><div><a class="back" href="#/assessments">← ${esc(t("common.back"))}</a>
      <h1>${esc(a.employee_name)}</h1>
      <p class="muted">${esc(t("report.title"))} · ${a.year} ${esc(t("period." + a.period))} · ${esc(t("reviewer." + a.reviewer_type))}
      ${a.reviewer_name ? " · " + esc(a.reviewer_name) : ""}</p>
      <p class="meta-line">${esc(t("position." + a.position_code))} · ${esc(a.outlet_name)} · ${esc(t("department." + a.department_code))} · ${esc(t("country." + a.country_code))}</p></div>
      <div class="head-r"><a class="btn-ghost" href="#/employee/${a.employee_id}">${esc(t("report.history"))} →</a>
      <a class="btn" href="#/360/${a.employee_id}">${esc(t("ts.view"))}</a></div></div>
    <div class="grid2">
      <section class="card"><h2>${esc(t("report.talent"))}</h2>${scoreTiles(a.talent)}
        <p class="muted small">${esc(t("report.version_calc", { v: a.questionnaire_version, items: arch && !(arch.ABILITY || []).includes("A9") ? "A1–A8" : "A1–A10" }))}</p>
        ${capabilityTiles(a.talent)}
        ${commTile(a.communication)}
        ${roleTile(a.role)}
      </section>
      <section class="card"><h2>${esc(t("report.nine_box"))} ${boxChip(a.nine_box.box_code)}</h2>${nineBoxGrid(a.nine_box.box_code)}</section>
      <section class="card"><h2>${esc(t("report.culture"))}</h2>${cultureBars(a.culture)}</section>
      <section class="card">${roleStandard(a.role_standard && Object.assign({ _m: a.talent && a.talent.mindset, _p: a.talent && a.talent.passion }, a.role_standard))}${gateAndRisk(a.nine_box)}
        <h3>${esc(t("form.biggest_strength"))}</h3><p>${esc(compLabel(a.biggest_strength))}</p>
        ${a.value_outcome ? `<p class="small">${esc(t("valout.q"))} <b>${esc(t("valout." + a.value_outcome))}</b>${a.value_evidence ? ` · ${esc(a.value_evidence)}` : ""}<br><span class="muted">${esc(t("valout.claim"))}</span></p>` : ""}
        <h3>${esc(t("form.biggest_development"))}</h3><p>${esc(compLabel(a.biggest_development))}</p>
        ${a.outstanding_example ? `<h3>${esc(t("form.outstanding_example"))}</h3><p class="quote">${esc(a.outstanding_example)}</p>` : ""}
        ${a.development_example ? `<h3>${esc(t("form.development_example"))}</h3><p class="quote">${esc(a.development_example)}</p>` : ""}
      </section>
    </div>
    ${a.growth ? growthPanel(Object.assign({}, a.growth, { year: a.year, period: a.period, history: [] }), true) : ""}
    <section class="card"><h2>${esc(t("report.responses"))}</h2>
      ${arch ? `<p class="muted">${esc(t("report.archived", { v: a.questionnaire_version }))}</p>` : ""}
      ${sections.map((s) => `<h3 class="sec-h">${esc(t("section.letter." + s.code))} · ${esc(t("section." + s.code))}</h3>
        <ol class="resp">${s.questions.map((q) => `<li><span class="qc">${q}</span><span class="qt">${esc(qText(q))}</span>
          <span class="rv rv-${a.responses[q]}">${esc(a.responses[q] === "NO" ? t("rating.short.NO") : a.responses[q])}</span>
          ${evidenceLine((a.evidence || {})[q])}</li>`).join("")}</ol>`).join("")}
    </section>`;
}
