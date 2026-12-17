// Manager access (V3.0 section 5): direct reports, their published outcomes, recommended development
// actions and approved plans. Managers cannot change scores, questions or final ratings.
import { t } from "../i18n.js?v=1b176b28bf26";
import { get, post, put } from "../api.js?v=1b176b28bf26";
import { esc, fmt, boxChip, options, toast, errMsg, posLabel, BOX_ORDER } from "../ui.js?v=1b176b28bf26";
import { progressChip } from "./my.js?v=1b176b28bf26";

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
        ${m.plans.length ? `<div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("v3.dev.action"))}</th><th>${esc(t("v3.dev.target"))}</th>
          <th>${esc(t("v3.dev.approval"))}</th><th>${esc(t("v3.dev.progress"))}</th></tr></thead><tbody>
          ${m.plans.map((p) => `<tr><td>${esc(p.action)}${p.follow_up ? `<span class="sub">${esc(p.follow_up)}</span>` : ""}</td>
            <td class="nowrap">${esc(p.target_date || "–")}</td><td>${esc(t("v3.approval." + p.approval))}</td>
            <td>${p.approval === "APPROVED" ? `<select class="input input-sm" data-plan="${p.id}">${options(["NOT_STARTED", "IN_PROGRESS", "DONE", "ON_HOLD"], p.progress, (c) => t("v3.progress." + c), { placeholder: false })}</select>`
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
      await post("/api/development", { employee_id: m.id, cycle_id: (m.latest && m.latest.cycle_id) || meta.latest_cycle_id,
        action: df.querySelector("#d_action").value, development_area: df.querySelector("#d_area").value,
        target_date: df.querySelector("#d_date").value });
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
  main.querySelectorAll("[data-cancel]").forEach((b) => b.onclick = () => { open = null; renderTeam(main, _a, ctx); });
}

function devForm(m, meta) {
  return `<form id="devf" class="subform">
    <h3>${esc(t("v3.team.recommend"))} · ${esc(m.full_name)}</h3>
    <p class="muted small">${esc(t("v3.team.recommend_note"))}</p>
    <div class="fgrid">
      <label class="field span2"><span>${esc(t("v3.dev.action"))}</span><input id="d_action" class="input" maxlength="200" required></label>
      <label class="field"><span>${esc(t("v3.dev.area"))}</span><select id="d_area" class="input">${options(meta.strength_options, "", (c) => t("dim." + c))}</select></label>
      <label class="field"><span>${esc(t("v3.dev.target"))}</span><input id="d_date" type="date" class="input"></label>
    </div>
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
