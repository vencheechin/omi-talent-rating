// Employee Portal (V3.0 section 4): My Dashboard, My History, My Happiness (confidential).
import { t } from "../i18n.js?v=53dfd75a7d1b";
import { get, put } from "../api.js?v=53dfd75a7d1b";
import { esc, fmt, boxChip, levelChip, levelOf, bandChip, compLabel, toast, errMsg, posLabel } from "../ui.js?v=53dfd75a7d1b";
import { growthPanel } from "./happiness.js?v=53dfd75a7d1b";

const cyc = (r) => `${r.year} ${t("period." + r.period)}`;

export function taskCard(task) {
  const who = task.reviewer_type === "SELF" ? t("v3.task.self") : task.employee_name;
  return `<li class="task${task.reminded_at ? " task-remind" : ""}">
    <div><b>${esc(who)}</b><small>${esc(t("reviewer." + task.reviewer_type))} · ${esc(cyc(task))}
      ${task.end_date ? " · " + esc(t("v3.task.due", { date: task.end_date })) : ""}</small>
      ${task.reopen_reason ? `<small class="warn-text">${esc(t("v3.task.reopened", { reason: task.reopen_reason }))}</small>` : ""}
      ${task.reminded_at ? `<small class="warn-text">${esc(t("v3.task.reminded"))}</small>` : ""}</div>
    <a class="btn btn-sm" href="#/task/${task.id}">${esc(t(task.has_draft ? "v3.task.continue" : "v3.task.start"))}</a></li>`;
}

export async function renderMyDashboard(main, _a, ctx) {
  const d = await get("/api/my/summary");
  const me = ctx.me;
  const latest = d.results[d.results.length - 1];
  main.innerHTML = `<div class="page-head"><div><h1>${esc(t("v3.me.hello", { name: me.full_name }))}</h1>
      <p class="meta-line">${esc(posLabel(me))} · ${esc(t("v3.level." + me.perm_level))}</p></div></div>
    ${me.must_change_password || !me.demo ? passwordCard(me) : ""}
    <div class="kpis">
      <div class="kpi${d.pending.length ? " kpi-warn" : ""}"><span>${esc(t("v3.me.pending"))}</span><b>${d.pending.length}</b></div>
      <div class="kpi"><span>${esc(t("v3.me.completed"))}</span><b>${d.completed_n}</b></div>
      <div class="kpi"><span>${esc(t("v3.me.goals"))}</span><b>${d.development.filter((p) => p.progress !== "DONE").length}</b>
        <small>${esc(t("v3.me.goals_done", { n: d.development.filter((p) => p.progress === "DONE").length }))}</small></div>
      <div class="kpi"><span>${esc(t("v3.me.growth"))}</span><b class="kpi-chip">${d.growth && d.growth.level ? esc(t("glevel." + d.growth.level)) : "–"}</b>
        ${d.growth && d.growth.target ? `<small>→ ${esc(t("glevel." + d.growth.target))}</small>` : ""}</div>
    </div>
    <div class="grid2">
      <section class="card"><h2>${esc(t("v3.me.todo"))}</h2>
        ${d.pending.length ? `<ul class="tasks">${d.pending.map(taskCard).join("")}</ul>` : `<p class="muted">${esc(t("v3.me.nothing"))}</p>`}
        <p><a href="#/tasks">${esc(t("v3.me.all_tasks"))} →</a></p></section>
      <section class="card"><h2>${esc(t("v3.me.results"))}</h2>
        ${latest ? `<p class="muted small">${esc(t("v3.me.results_note"))}</p>
          <div class="tiles">${["mindset", "passion", "ability"].map((k) => `<div class="tile"><span class="tile-k">${esc(t("talent." + k))}</span>
            <span class="tile-v">${fmt(latest[k])}</span>${bandChip(latest[k])}</div>`).join("")}</div>
          <p>${esc(cyc(latest))}: ${boxChip(latest.final_box || latest.box_code)}
            <small class="muted">${esc(t(latest.final_box ? "v3.box.final" : "v3.box.system"))}</small></p>
          <p><a href="#/employee/${me.employee_id}">${esc(t("v3.me.journey"))} →</a></p>`
          : `<p class="muted">${esc(t("v3.me.no_results"))}</p>`}</section>
    </div>
    <section class="card"><h2>${esc(t("v3.me.dev"))}</h2>
      ${d.development.length ? `<div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("v3.dev.action"))}</th><th>${esc(t("v3.dev.area"))}</th><th>${esc(t("plan.q1"))}</th>
        <th>${esc(t("v3.dev.responsible"))}</th><th>${esc(t("v3.dev.target"))}</th><th>${esc(t("v3.dev.progress"))}</th></tr></thead><tbody>
        ${d.development.map((p) => `<tr><td>${esc(p.action)}${p.follow_up ? `<span class="sub">${esc(p.follow_up)}</span>` : ""}</td>
          <td>${p.development_area ? esc(compLabel(p.development_area)) : "–"}</td>
          <td>${p.contribution_area ? esc(t("happy." + p.contribution_area)) + (p.contribution_component ? `<span class="sub">${esc(t(`happy.${p.contribution_area}.${p.contribution_component}`))}</span>` : "") : "–"}</td>
          <td>${esc(p.responsible_name || "–")}</td>
          <td class="nowrap">${esc(p.target_date || "–")}</td><td>${progressChip(p.progress)}</td></tr>`).join("")}</tbody></table></div>`
        : `<p class="muted">${esc(t("v3.me.no_dev"))}</p>`}</section>`;
  bindPassword(main, ctx);
}

export const progressChip = (p) => `<span class="chip pg-${(p || "").toLowerCase()}">${esc(t("v3.progress." + p))}</span>`;

function passwordCard(me) {
  return `<details class="card pw-card"${me.must_change_password ? " open" : ""}><summary><b>${esc(t("v3.pw.title"))}</b>
      ${me.must_change_password ? `<span class="warn-text"> · ${esc(t("v3.pw.must"))}</span>` : ""}</summary>
    <form id="pwf" class="fgrid" novalidate>
      <label class="field"><span>${esc(t("v3.pw.current"))}</span><input class="input" type="password" id="pw0" autocomplete="current-password"></label>
      <label class="field"><span>${esc(t("v3.pw.new"))}</span><input class="input" type="password" id="pw1" autocomplete="new-password"></label>
      <label class="field"><span>${esc(t("v3.pw.repeat"))}</span><input class="input" type="password" id="pw2" autocomplete="new-password"></label>
      <div class="actions span2"><button class="btn" type="submit">${esc(t("v3.pw.save"))}</button><small class="muted">${esc(t("v3.pw.rule"))}</small></div>
    </form></details>`;
}

function bindPassword(main, ctx) {
  const f = main.querySelector("#pwf");
  if (!f) return;
  f.onsubmit = async (e) => {
    e.preventDefault();
    const [a, b, c] = ["#pw0", "#pw1", "#pw2"].map((s) => f.querySelector(s).value);
    if (b !== c) { toast(t("v3.pw.mismatch"), "err"); return; }
    try {
      await put("/api/me/password", { current: a, new: b });
      ctx.me.must_change_password = 0;
      toast(t("v3.pw.done"));
      f.reset();
    } catch (x) { toast(errMsg(x), "err"); }
  };
}

export async function renderHistory(main, _a, ctx) {
  const d = await get("/api/my/history");
  const scores = (a) => ["mindset", "passion", "ability"].map((k) => `<td class="num">${fmt(a[k])}</td>`).join("");
  const table = (list, kind) => list.length ? `<div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("common.cycle"))}</th>
      <th>${esc(t(kind === "given" ? "common.employee_name" : "v3.hist.from"))}</th><th>${esc(t("common.reviewer_type"))}</th>
      <th class="num">${esc(t("talent.mindset"))}</th><th class="num">${esc(t("talent.passion"))}</th><th class="num">${esc(t("talent.ability"))}</th>
      <th>${esc(t("v3.hist.version"))}</th></tr></thead><tbody>
      ${list.map((a) => `<tr class="click" data-href="#/assessment/${a.id}"><td class="nowrap">${esc(cyc(a))}</td>
        <td>${esc(kind === "given" ? a.employee_name : (a.reviewer_name || t("v3.hist.anon", { group: t("reviewer." + a.reviewer_type) })))}
          ${a.superseded_by ? `<span class="sub">${esc(t("v3.hist.replaced"))}</span>` : ""}</td>
        <td>${esc(t("reviewer." + a.reviewer_type))}</td>${scores(a)}<td>${esc(a.questionnaire_version || "")}</td></tr>`).join("")}
      </tbody></table></div>` : `<p class="muted">${esc(t("common.none"))}</p>`;
  main.innerHTML = `<div class="page-head"><div><h1>${esc(t("v3.nav.history"))}</h1>
      <p class="muted">${esc(t("v3.hist.sub"))}</p></div></div>
    <section class="card"><h2>${esc(t("v3.hist.received"))}</h2><p class="muted small">${esc(t("v3.hist.received_note"))}</p>${table(d.received, "received")}</section>
    <section class="card"><h2>${esc(t("v3.hist.given"))}</h2>${table(d.given, "given")}</section>`;
  main.querySelectorAll("tr[data-href]").forEach((r) => r.onclick = () => { location.hash = r.dataset.href; });
}

export async function renderMyHappiness(main, _a, ctx) {
  const e = await get("/api/employees/" + ctx.me.employee_id);
  main.innerHTML = `<div class="page-head"><div><h1>${esc(t("v3.nav.myhappy"))}</h1>
      <p class="muted">${esc(t("v3.happy.private"))}</p></div></div>
    ${growthPanel(e.growth, e.growth_visible)}`;
}
