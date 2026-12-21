// Personal Happiness Dashboard (Section 3.0 data). Separate from talent dashboards.
import { t } from "../i18n.js?v=608d169e0fcf";
import { get, onSessionChange } from "../api.js?v=608d169e0fcf";
import { esc, fmt, options, cycleLabel } from "../ui.js?v=608d169e0fcf";
import { lineChart, heat, heatLegend } from "../charts.js?v=608d169e0fcf";

const TABS = ["heatmap", "trend", "interest", "mastery"];
const st = { cycle: null, by: "department", grain: "Q", f: { outlet_id: "", department_id: "", position_code: "", country_code: "" } };
onSessionChange(() => { st.cycle = null; st.f = { outlet_id: "", department_id: "", position_code: "", country_code: "" }; });
const LEVEL_TONE = { APPRENTICE: "n2", GROWTH_MINDSET: "n1", VALUE_CREATOR: "g2", MASTERY: "g3" };

const groupLabel = (by, g) => by === "department" ? t("department." + g.key) : by === "country" ? t("country." + g.key)
  : by === "position" ? t("position." + g.key) : g.label;

function filterQs() {
  return Object.entries(st.f).filter(([, v]) => v).map(([k, v]) => `&${k}=${encodeURIComponent(v)}`).join("");
}

export async function renderHappiness(main, [tab], ctx) {
  if (!TABS.includes(tab)) { location.hash = "#/happy/heatmap"; return; }
  const { meta, me } = ctx;
  const cycles = meta.growth_cycles;
  if (!st.cycle && cycles.length) st.cycle = cycles[0].id;
  const fsel = (k, list, allKey) => `<label>${esc(t("common." + k.replace(/_id|_code/, "")))}<select class="input" data-f="${k}">
      <option value="">${esc(t(allKey))}</option>${options(list, st.f[k], null, { placeholder: false })}</select></label>`;
  const filters = `
    ${fsel("outlet_id", meta.outlets.map((o) => ({ value: o.id, label: o.name })), "common.outlet_all")}
    ${fsel("department_id", meta.departments.map((d) => ({ value: d.id, label: t("department." + d.code) })), "common.department_all")}
    ${fsel("position_code", meta.positions.map((p) => ({ value: p.code, label: t("position." + p.code) })), "common.position_all")}
    ${fsel("country_code", meta.countries.map((c) => ({ value: c, label: t("country." + c) })), "common.country_all")}`;
  const top = tab === "trend"
    ? `<div class="seg-ctl" role="group" aria-label="${esc(t("trend.grain"))}">${["Q", "H", "Y"].map((g) =>
      `<button type="button" data-grain="${g}" class="${st.grain === g ? "on" : ""}" aria-pressed="${st.grain === g}">${esc(t("trend.grain." + g))}</button>`).join("")}</div>`
    : `<label>${esc(t("common.cycle"))}<select id="cyc" class="input">${options(cycles.map((c) => ({ value: c.id, label: cycleLabel(c) })), st.cycle, null, { placeholder: false })}</select></label>`;
  const byCtl = tab === "heatmap" ? `<label>${esc(t("common.group_by"))}<select id="by" class="input">${options(
    ["outlet", "department", "position", "country"].map((b) => ({ value: b, label: t("common." + b) })), st.by, null, { placeholder: false })}</select></label>` : "";

  main.innerHTML = `
    <div class="page-head"><div><h1>${esc(t("hd.title"))}</h1><p class="muted">${esc(t("hd.scope." + me.role))} ${esc(t("hd.private"))}</p></div>
      <div class="filters">${top}${byCtl}</div></div>
    <nav class="tabs" role="tablist">${TABS.map((x) => `<a role="tab" href="#/happy/${x}" class="${x === tab ? "on" : ""}" aria-selected="${x === tab}">${esc(t("hd." + x))}</a>`).join("")}</nav>
    <div class="filters hfilters"><span class="muted">${esc(t("hd.filter"))}</span>${filters}</div>
    <div id="hd"><p class="muted pad">${esc(t("common.loading"))}</p></div>`;

  const rerender = () => renderHappiness(main, [tab], ctx);
  const cyc = main.querySelector("#cyc"); if (cyc) cyc.onchange = () => { st.cycle = Number(cyc.value); rerender(); };
  const by = main.querySelector("#by"); if (by) by.onchange = () => { st.by = by.value; rerender(); };
  main.querySelectorAll("[data-grain]").forEach((b) => b.onclick = () => { st.grain = b.dataset.grain; rerender(); });
  main.querySelectorAll("[data-f]").forEach((s) => s.onchange = () => { st.f[s.dataset.f] = s.value; rerender(); });

  const el = main.querySelector("#hd");
  if (!cycles.length) { el.innerHTML = `<p class="card muted pad">${esc(t("common.none"))}</p>`; return; }
  const q = `cycle_id=${st.cycle}${filterQs()}`;
  if (tab === "heatmap") return heatmapView(el, await get(`/api/happiness/heatmap?${q}&by=${st.by}`));
  if (tab === "trend") return trendView(el, await get(`/api/happiness/trend?grain=${st.grain}${filterQs()}`));
  if (tab === "interest") return interestView(el, await get(`/api/happiness/interests?${q}`));
  if (tab === "mastery") return masteryView(el, await get(`/api/happiness/mastery?${q}`));
}

function heatmapView(el, d) {
  if (!d.org.n) { el.innerHTML = `<p class="card muted pad">${esc(t("common.none"))}</p>`; return; }
  const W = d.wealth;
  const table = (key, cell) => `<div class="tscroll"><table class="tbl heatmap"><thead><tr><th>${esc(t("common." + d.by))}</th>
      ${W.map((w) => `<th class="num">${esc(t("wealth." + w))}</th>`).join("")}<th class="num">n</th></tr></thead><tbody>
      <tr class="org"><td>${esc(t("common.organisation"))}</td>${W.map((w) => cell(d.org[key][w])).join("")}<td class="num muted">${d.org.n}</td></tr>
      ${d.groups.map((g) => `<tr><td>${esc(groupLabel(d.by, g))}</td>${W.map((w) => cell(g[key][w])).join("")}<td class="num muted">${g.n}</td></tr>`).join("")}
    </tbody></table></div>`;
  const prog = (v) => `<td class="num ${v > 0.05 ? "up" : v < -0.05 ? "down" : ""}">${v == null ? "–" : (v > 0 ? "+" : "") + fmt(v)}</td>`;
  el.innerHTML = `
    <div class="kpis">${W.map((w) => `<div class="kpi"><span>${esc(t("wealth." + w))}</span><b>${fmt(d.org.satisfaction[w])}</b>
      <small>${esc(t("h.priority"))} · ${esc(t("prio.HIGH"))} ${d.org.high_priority[w] ?? "–"}%</small></div>`).join("")}</div>
    <section class="card"><h2>${esc(t("hd.heat_title"))}</h2><p class="muted small">${esc(t("hd.heat_sub"))}</p>
      ${table("satisfaction", (v) => `<td class="hm" ${heat(v)}>${fmt(v)}</td>`)}${heatLegend()}</section>
    <div class="grid2 grid-wide">
      <section class="card"><h2>${esc(t("hd.progress"))}</h2>${table("progress", prog)}</section>
      <section class="card"><h2>${esc(t("hd.high_priority"))}</h2>${table("high_priority", (v) => `<td class="num">${v == null ? "–" : v + "%"}</td>`)}</section>
    </div>`;
}

function trendView(el, d) {
  if (!d.series.length) { el.innerHTML = `<p class="card muted pad">${esc(t("common.none"))}</p>`; return; }
  const x = d.series.map((s) => s.bucket);
  const chart = lineChart(d.wealth.map((w) => ({ key: w, label: t("wealth." + w), values: d.series.map((s) => s.satisfaction[w]) })), x,
    { min: 1, max: 5, refLines: [] });
  el.innerHTML = `
    <section class="card"><h2>${esc(t("hd.trend"))}</h2><p class="muted small">${esc(t("hd.trend_sub"))}</p>${chart}</section>
    <section class="card"><div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("trend.period"))}</th>
      ${d.wealth.map((w) => `<th class="num">${esc(t("wealth." + w))}</th>`).join("")}<th class="num">n</th></tr></thead><tbody>
      ${d.series.slice().reverse().map((s) => `<tr><td class="nowrap">${esc(s.bucket)}</td>${d.wealth.map((w) => {
        const c = s.change[w];
        return `<td class="num"><b>${fmt(s.satisfaction[w])}</b>${c != null ? ` <span class="${c > 0.04 ? "up" : c < -0.04 ? "down" : "muted"}">${c > 0 ? "▲" : c < 0 ? "▼" : "="}${fmt(Math.abs(c))}</span>` : ""}
          <small class="sub"><span class="up">↑${s.improved_pct[w] ?? "–"}%</span> · <span class="down">↓${s.declined_pct[w] ?? "–"}%</span></small></td>`;
      }).join("")}<td class="num muted">${s.n}</td></tr>`).join("")}
    </tbody></table></div>
    <p class="note">▲▼ ${esc(t("hd.change"))} · ↑ ${esc(t("hd.improved"))} · ↓ ${esc(t("hd.declined"))} (${esc(t("h.progress"))})</p></section>`;
}

function rankBars(title, list, label, n) {
  const max = Math.max(1, ...list.map((x) => x.n));
  return `<section class="card"><h2>${esc(title)}</h2><ul class="rank">${list.filter((x) => x.n).map((x) =>
    `<li><span class="rank-l">${esc(label(x.code))}</span><span class="rank-t"><i style="width:${(x.n / max) * 100}%"></i></span>
      <span class="rank-v">${esc(t("hd.n_employees", { n: x.n }))}</span></li>`).join("") || `<li class="muted">${esc(t("common.none"))}</li>`}</ul>
    <p class="note">${esc(t("common.n_assessed", { n }))}</p></section>`;
}

function interestView(el, d) {
  if (!d.n) { el.innerHTML = `<p class="card muted pad">${esc(t("common.none"))}</p>`; return; }
  el.innerHTML = `<div class="grid2 grid-wide">
    ${rankBars(t("hd.dev_skills"), d.dev_skills, (c) => t("skill." + c), d.n)}
    ${rankBars(t("hd.priority_wealth"), d.priority_wealth, (c) => t("wealth." + c), d.n)}
    ${rankBars(t("hd.core_skills"), d.core_skills, (c) => t("skill." + c), d.n)}
    ${rankBars(t("hd.priority_skills"), d.priority_skills, (c) => t("skill." + c), d.n)}</div>`;
}

function masteryView(el, d) {
  if (!d.total.n) { el.innerHTML = `<p class="card muted pad">${esc(t("common.none"))}</p>`; return; }
  const bar = (counts, n) => `<div class="sb-bar">${d.levels.map((l) => counts[l]
    ? `<span class="seg tone-${LEVEL_TONE[l]}" style="width:${(counts[l] / n) * 100}%" title="${esc(t("glevel." + l))}: ${counts[l]}">${counts[l] / n >= 0.08 ? counts[l] : ""}</span>` : "").join("")}</div>`;
  const legend = `<div class="legend">${d.levels.map((l) => `<span><i class="sw tone-${LEVEL_TONE[l]}"></i>${esc(t("glevel." + l))}</span>`).join("")}</div>`;
  const rows = (key) => [["__org", t("common.organisation"), d.total], ...d.groups.map((g) => [g.key, t("department." + g.key), g])]
    .map(([, label, g]) => `<div class="sb-row"><div class="sb-label">${esc(label)}</div>${bar(g[key], g.n)}<div class="sb-n">${g.n}</div></div>`).join("");
  el.innerHTML = `
    <div class="kpis">${d.levels.map((l) => `<div class="kpi kpi-${LEVEL_TONE[l]}"><span>${esc(t("glevel." + l))}</span><b>${d.total.current[l]}</b>
      <small>→ ${d.total.target[l]} ${esc(t("hd.target"))}</small></div>`).join("")}
      <div class="kpi"><span>${esc(t("hd.moving_up"))}</span><b>${d.total.moving_up}</b><small>${Math.round(100 * d.total.moving_up / d.total.n)}%</small></div></div>
    <div class="grid2 grid-wide">
      <section class="card"><h2>${esc(t("hd.current"))} · ${esc(t("common.department"))}</h2>${legend}<div class="sb">${rows("current")}</div></section>
      <section class="card"><h2>${esc(t("hd.target"))} · ${esc(t("common.department"))}</h2>${legend}<div class="sb">${rows("target")}</div></section>
    </div>`;
}

/** Personal Growth panel for profile pages (separate from talent rating). */
export function growthPanel(g, visible) {
  if (!visible) return `<section class="card growth-card"><h2>${esc(t("pg.title"))}</h2><p class="muted">${esc(t("pg.not_visible"))}</p></section>`;
  if (!g) return `<section class="card growth-card"><h2>${esc(t("pg.title"))}</h2><p class="muted">${esc(t("pg.none"))}</p></section>`;
  const W = ["TIME", "RELATIONSHIP", "PHYSICAL", "MENTAL", "MONEY"];
  const hist = g.history || [];
  const sm = g.summary;
  const na = `<span class="muted">${esc(t("h.not_answered"))}</span>`;
  const lv = (c) => c ? `<span class="chip tone-${LEVEL_TONE[c]}">${esc(t("glevel." + c))}</span>` : "–";
  const det = g.skill_detail || {};
  return `<section class="card growth-card"><h2>${esc(t("pg.title"))}</h2>
    <p class="muted small">${esc(t("pg.from", { cycle: `${g.year} ${t("period." + g.period)}` }))} · ${esc(t("hd.private"))}</p>
    ${sm && sm.answered ? `<div class="h-summary"><b>${esc(t("h.summary"))}</b>
      <span>${esc(t("h.summary.avg", { n: sm.answered }))}: <b>${sm.average.toFixed(1)}</b></span>
      ${sm.target_average != null ? `<span>${esc(t("h.summary.target"))}: <b>${sm.target_average.toFixed(1)}</b></span>` : ""}
      <small class="muted">${esc(t("h.summary.note"))}</small></div>` : ""}
    <div class="grid2">
      <div><h3>${esc(t("h.part1"))}</h3><div class="tscroll"><table class="tbl"><thead><tr><th></th><th class="num">${esc(t("h.satisfaction"))}</th>
        <th class="num">${esc(t("h.target"))}</th><th>${esc(t("h.progress"))}</th><th>${esc(t("h.priority"))}</th></tr></thead><tbody>
        ${W.map((w) => { const r = g.wealth[w] || {}; return `<tr><td>${esc(t("wealth." + w))}</td>
          <td class="num">${r.satisfaction != null ? `<span class="sat sat-${r.satisfaction}">${r.satisfaction}</span>` : na}</td>
          <td class="num">${r.target != null ? `<span class="sat sat-${r.target}">${r.target}</span>` : "–"}</td>
          <td class="${/IMPROVED/.test(r.progress) ? "up" : /WORSE/.test(r.progress) ? "down" : ""}">${r.progress ? esc(t("prog." + r.progress)) : "–"}</td>
          <td>${r.priority ? esc(t("prio." + r.priority)) : "–"}</td></tr>`; }).join("")}</tbody></table></div>
        ${hist.length > 1 ? `<h3>${esc(t("pg.wealth_history"))}</h3>` + lineChart(W.map((w) => ({ key: w, label: t("wealth." + w), values: hist.map((h) => h.wealth[w] ?? null) })),
          hist.map((h) => h.bucket), { min: 1, max: 5, refLines: [], height: 200 }) : ""}
      </div>
      <div><h3>${esc(t("h.part2"))}</h3>
        <h4 class="dim-h">${esc(t("h.part2.master"))}</h4>
        <dl class="dl"><dt>${esc(t("h.core_skill"))}</dt><dd><b>${g.core_skill ? esc(t("skill." + g.core_skill)) : "–"}</b></dd>
          <dt>${esc(t("pg.level"))}</dt><dd>${lv(g.current_level)} → ${lv(g.target_level)}</dd>
          <dt>${esc(t("h.core_progress"))}</dt><dd>${g.core_progress ? esc(t("v3.progress." + g.core_progress)) : "–"}</dd></dl>
        <h4 class="dim-h">${esc(t("h.part2.many"))}</h4>
        ${g.skills.length ? `<table class="tbl tbl-tight"><tbody>${g.skills.map((s) => { const d = det[s] || {};
          return `<tr><td>${esc(t("skill." + s))}</td><td>${lv(d.current_level)} → ${lv(d.target_level)}</td>
            <td>${d.progress ? esc(t("v3.progress." + d.progress)) : "–"}</td></tr>`; }).join("")}</tbody></table>` : "<p>–</p>"}
        <h3>${esc(t("pg.priorities"))}</h3>
        <dl class="dl"><dt>${esc(t("h.priority_wealth"))}</dt><dd><b>${g.priority_wealth ? esc(t("wealth." + g.priority_wealth)) : "–"}</b></dd>
          <dt>${esc(t("h.priority_skill"))}</dt><dd><b>${g.priority_skill ? esc(t("skill." + g.priority_skill)) : "–"}</b></dd></dl>
      </div>
    </div></section>`;
}
