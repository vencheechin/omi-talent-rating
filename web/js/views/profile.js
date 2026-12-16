// Employee profile: official score history, Nine Box movement and all visible assessments.
import { t } from "../i18n.js";
import { get } from "../api.js";
import { esc, fmt, boxChip, cycleLabel, posLabel, levelChip, levelOf } from "../ui.js";
import { growthPanel } from "./happiness.js";
import { orgPanel } from "./org.js";
import { lineChart } from "../charts.js";

export async function renderProfile(main, [id], ctx) {
  const [e, list] = await Promise.all([get("/api/employees/" + id), get("/api/assessments?employee_id=" + id)]);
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
    <h2 class="panel-h">${esc(t("pg.talent"))}</h2>
    ${latest ? `<div class="kpis">${["mindset", "passion", "ability"].map((k) => `<div class="kpi${below(k) ? " kpi-warn" : ""}"><span>${esc(t("talent." + k))}</span>
      <b>${fmt(latest[k])}</b><small>${levelChip(levelOf(latest[k]))} ${esc(latest.bucket)}</small>
      ${below(k) ? `<small class="warn-text">${esc(t("flag.BELOW_ROLE_STANDARD"))} (≥ ${rsMin.toFixed(1)})</small>` : ""}</div>`).join("")}
      <div class="kpi"><span>${esc(t("report.nine_box"))}</span><b class="kpi-chip">${boxChip(Object.keys(latest.boxes).find((b) => latest.boxes[b]))}</b><small>${esc(latest.bucket)}</small></div></div>` : ""}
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
    ${orgPanel(e.org)}
    ${growthPanel(e.growth, e.growth_visible)}
    <section class="card"><h2>${esc(t("profile.assessments"))}</h2>
      ${list.length ? `<div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("common.cycle"))}</th><th>${esc(t("common.reviewer_type"))}</th>
        <th class="hide-sm">${esc(t("common.reviewer"))}</th><th class="num">${esc(t("talent.mindset"))}</th><th class="num">${esc(t("talent.passion"))}</th>
        <th class="num">${esc(t("talent.ability"))}</th><th>${esc(t("report.nine_box"))}</th></tr></thead><tbody>
        ${list.map((a) => `<tr><td class="nowrap"><a href="#/assessment/${a.id}">${a.year} ${esc(a.period)}</a></td><td>${esc(t("reviewer." + a.reviewer_type))}</td>
          <td class="hide-sm">${a.reviewer_name ? esc(a.reviewer_name) : `<i class="muted">${esc(t("common.anonymous"))}</i>`}</td>
          <td class="num">${fmt(a.mindset)}</td><td class="num">${fmt(a.passion)}</td><td class="num">${fmt(a.ability)}</td><td>${boxChip(a.box_code)}</td></tr>`).join("")}
        </tbody></table></div>` : `<p class="muted">${esc(t("list.empty"))}</p>`}</section>`;
}
