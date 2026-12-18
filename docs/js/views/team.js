// Manager access (V3.0 section 5): direct reports, their published outcomes, recommended development
// actions and approved plans. Managers cannot change scores, questions or final ratings.
import { t } from "../i18n.js?v=ae94c159d58f";
import { get, post, put } from "../api.js?v=ae94c159d58f";
import { esc, fmt, boxChip, options, toast, errMsg, posLabel, BOX_ORDER, compOptions, compLabel } from "../ui.js?v=ae94c159d58f";
import { progressChip } from "./my.js?v=ae94c159d58f";

let open = null;   // employee id with the form open

export async function renderTeam(main, _a, ctx) {
  const d = await get("/api/my/team");
  const meta = ctx.meta;
  main.innerHTML = `<div class="page-head"><div><h1>${esc(t("v3.nav.team"))}</h1><p class="muted">${esc(t("v3.team.sub"))}</p></div></div>
    ${d.members.length ? d.members.map((m) => {
      const r = m.latest;
      return `<section class="card team-m">
        <div class="team-h"><div><h2><a href="#/employee/${m.id}">${esc(m.full_name)}</a></h2>
          <p class="meta-line">${esc(m.employee_no)} · ${esc(posLabel(m))} · ${esc(m.outlet_name)}</p></div>
          ${r ? `<div class="team-r"><small class="muted">${esc(`${r.year} ${t("period." + r.period)}`)}</small>
            <div class="mpa">${["mindset", "passion", "ability"].map((k) => `<span>${esc(t("talent." + k))} <b>${fmt(r[k])}</b></span>`).join("")}</div>
            <div class="boxes3"><span>${esc(t("v3.box.system"))} ${boxChip(r.box_code)}</span>
              <span>${esc(t("v3.box.proposed"))} ${r.proposed_box ? boxChip(r.proposed_box) : "–"}</span>
              <span>${esc(t("v3.box.final"))} ${r.final_box ? boxChip(r.final_box) : "–"}</span></div></div>`
            : `<p class="muted">${esc(t("v3.team.no_result"))}</p>`}</div>
        ${m.plans.length ? `<div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("v3.dev.area"))}</th><th>${esc(t("plan.q1"))}</th><th>${esc(t("v3.dev.action"))}</th><th>${esc(t("v3.dev.target"))}</th>
          <th>${esc(t("v3.dev.approval"))}</th><th>${esc(t("v3.dev.progress"))}</th></tr></thead><tbody>
          ${m.plans.map((p) => `<tr><td>${esc(compLabel(p.development_area))}</td>
            <td>${p.contribution_area ? esc(t("happy." + p.contribution_area)) + (p.contribution_component ? `<span class="sub">${esc(t(`happy.${p.contribution_area}.${p.contribution_component}`))}</span>` : "") : "–"}</td>
            <td>${esc(p.action)}${p.follow_up ? `<span class="sub">${esc(p.follow_up)}</span>` : ""}</td>
            <td class="nowrap">${esc(p.target_date || "–")}</td><td>${esc(t("v3.approval." + p.approval))}</td>
            <td>${p.approval === "APPROVED" ? `<select class="input input-sm" data-plan="${p.id}">${options(meta.dev_progress.concat(p.progress === "ON_HOLD" ? ["ON_HOLD"] : []), p.progress, (c) => t("v3.progress." + c), { placeholder: false })}</select>`
              : progressChip(p.progress)}</td></tr>`).join("")}</tbody></table></div>` : ""}
        <div class="actions"><button type="button" class="btn-ghost" data-open="${m.id}">${esc(t("v3.team.recommend"))}</button>
          ${r ? `<button type="button" class="btn-ghost" data-open="${m.id}" data-kind="box">${esc(t("v3.team.propose"))}</button>` : ""}</div>
        ${open && open.id === m.id ? (open.kind === "box" ? boxForm(m) : devForm(m, meta)) : ""}
      </section>`;
    }).join("") : `<section class="card"><p class="muted">${esc(t("v3.team.none"))}</p></section>`}`;

  main.querySelectorAll("[data-open]").forEach((b) => b.onclick = () => {
    open = { id: Number(b.dataset.open), kind: b.dataset.kind || "dev" };
    renderTeam(main, _a, ctx);
  });
  main.querySelectorAll("[data-plan]").forEach((s) => s.onchange = async () => {
    try { await put("/api/development/" + s.dataset.plan, { progress: s.value }); toast(t("v3.saved")); } catch (e) { toast(errMsg(e), "err"); }
  });
  const df = main.querySelector("#devf");
  if (df) df.onsubmit = async (e) => {
    e.preventDefault();
    const m = d.members.find((x) => x.id === open.id);
    try {
      const v = (id) => (df.querySelector(id) || {}).value || "";
      await post("/api/development", { employee_id: m.id, cycle_id: (m.latest && m.latest.cycle_id) || meta.latest_cycle_id,
        action: v("#d_action"), strength: v("#d_strength"), development_area: v("#d_area"), target_date: v("#d_date"),
        contribution_area: v("#d_q1"), contribution_component: v("#d_q2"), progress: v("#d_q5") || "NOT_STARTED",
        value_outcome: v("#d_vo"), value_evidence: v("#d_ve") });
      open = null; toast(t("v3.team.recommended")); renderTeam(main, _a, ctx);
    } catch (x) { toast(errMsg(x), "err"); }
  };
  const bf = main.querySelector("#boxf");
  if (bf) bf.onsubmit = async (e) => {
    e.preventDefault();
    const m = d.members.find((x) => x.id === open.id);
    try {
      await post("/api/calibration/propose", { employee_id: m.id, cycle_id: m.latest.cycle_id,
        box_code: bf.querySelector("#b_box").value, justification: bf.querySelector("#b_why").value });
      open = null; toast(t("v3.saved")); renderTeam(main, _a, ctx);
    } catch (x) { toast(errMsg(x), "err"); }
  };
  if (df) {   // Q2 follows Q1; the value-creation outcome appears when Value Creation is the strength
    const q1 = df.querySelector("#d_q1"), q2 = df.querySelector("#d_q2"), str = df.querySelector("#d_strength");
    q1.onchange = () => {
      const items = ((meta.growth.three_happiness || []).find((g) => g.code === q1.value) || { items: [] }).items;
      q2.innerHTML = `<option value="">${esc(t(q1.value ? "common.select" : "plan.q2_first"))}</option>` +
        items.map((c) => `<option value="${c}">${esc(t(`happy.${q1.value}.${c}`))}</option>`).join("");
      q2.disabled = !q1.value;
    };
    str.onchange = () => { df.querySelector("#d_value").hidden = str.value !== "P05"; };
  }
  main.querySelectorAll("[data-cancel]").forEach((b) => b.onclick = () => { open = null; renderTeam(main, _a, ctx); });
}

function devForm(m, meta) {
  return `<form id="devf" class="subform">
    <h3>${esc(t("v3.team.recommend"))} · ${esc(m.full_name)}</h3>
    <p class="muted small">${esc(t("v3.team.recommend_note"))}</p>
    <div class="fgrid fgrid-2">
      <label class="field"><span>${esc(t("form.biggest_strength"))}</span><select id="d_strength" class="input">${compOptions(meta, "")}</select></label>
      <label class="field"><span>${esc(t("form.biggest_development"))}</span><select id="d_area" class="input">${compOptions(meta, "")}</select></label>
    </div>
    <div class="fgrid fgrid-2 value-out" id="d_value" hidden>
      <label class="field"><span>${esc(t("valout.q"))}</span><select id="d_vo" class="input">${options(meta.value_outcomes, "", (c) => t("valout." + c))}</select></label>
      <label class="field"><span>${esc(t("valout.evidence"))}</span><input id="d_ve" class="input" maxlength="200"></label>
      <p class="muted small span2">${esc(t("valout.claim"))}</p></div>
    <h4 class="dim-h">${esc(t("happy.title"))} <small>${esc(t("happy.purpose"))}</small></h4>
    <div class="fgrid">
      <label class="field"><span>Q1. ${esc(t("plan.q1"))}</span><select id="d_q1" class="input">${options((meta.growth.three_happiness || []).map((g) => g.code), "", (c) => t("happy." + c))}</select></label>
      <label class="field"><span>Q2. ${esc(t("plan.q2"))}</span><select id="d_q2" class="input" disabled><option value="">${esc(t("plan.q2_first"))}</option></select></label>
      <label class="field span2"><span>Q3. ${esc(t("plan.q3"))}</span><input id="d_action" class="input" maxlength="200" required></label>
      <label class="field"><span>Q4. ${esc(t("plan.q4"))}</span><input id="d_date" type="date" class="input"></label>
      <label class="field"><span>Q5. ${esc(t("plan.q5"))}</span><select id="d_q5" class="input">${options(meta.dev_progress, "NOT_STARTED", (c) => t("v3.progress." + c), { placeholder: false })}</select></label>
    </div>
    <p class="muted small">${esc(t("plan.not_scored"))}</p>
    <div class="actions"><button class="btn" type="submit">${esc(t("v3.save"))}</button><button type="button" class="btn-ghost" data-cancel>${esc(t("v3.cancel"))}</button></div></form>`;
}

function boxForm(m) {
  return `<form id="boxf" class="subform">
    <h3>${esc(t("v3.team.propose"))} · ${esc(m.full_name)}</h3>
    <p class="muted small">${esc(t("v3.team.propose_note"))}</p>
    <div class="fgrid">
      <label class="field"><span>${esc(t("v3.box.proposed"))}</span><select id="b_box" class="input" required>${options(BOX_ORDER, "", (c) => t("box." + c))}</select></label>
      <label class="field span2"><span>${esc(t("v3.cal.justification"))}</span><textarea id="b_why" class="input" rows="2" maxlength="500" required></textarea></label>
    </div>
    <div class="actions"><button class="btn" type="submit">${esc(t("v3.save"))}</button><button type="button" class="btn-ghost" data-cancel>${esc(t("v3.cancel"))}</button></div></form>`;
}
