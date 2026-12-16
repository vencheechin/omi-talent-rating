// 360° view: Self vs Manager vs Peers vs Subordinates for one employee in one cycle.
import { t } from "../i18n.js?v=d842dc8688a3";
import { get } from "../api.js?v=d842dc8688a3";
import { esc, fmt, boxChip, options, cycleLabel } from "../ui.js?v=d842dc8688a3";

const GROUPS = ["SELF", "MANAGER", "PEER", "DIRECT_REPORT"];
const cycleChoice = {};   // employee id -> chosen cycle

const findingChip = (f) => f ? `<span class="find find-${f.toLowerCase()}">${esc(t("find." + f))}</span>` : "";
const gapCell = (g) => g == null ? `<td class="num muted">–</td>`
  : `<td class="num gap ${g >= 1 ? "gap-pos" : g <= -1 ? "gap-neg" : ""}">${g > 0 ? "+" : ""}${fmt(g)}</td>`;

function raterLabel(r) {
  const base = t("ts.group1." + r.group);
  if (r.group === "SELF") return base;
  const n = r.group === "MANAGER" ? "" : " " + r.index;
  return base + n + (r.name ? " · " + r.name : "");
}

/** One row of the dot plot: a 1–5 track with one marker per group + the Others average. */
function dotRow(label, item) {
  const x = (v) => ((v - 1) / 4) * 100;
  const marks = GROUPS.map((g) => {
    const v = item.groups[g].avg;
    return v == null ? "" : `<i class="dot dot-${g.toLowerCase()}" style="left:${x(v)}%" title="${esc(t("ts.group." + g))}: ${fmt(v)}"></i>`;
  }).join("");
  const others = item.others == null ? "" : `<i class="dot-others" style="left:${x(item.others)}%" title="${esc(t("ts.others"))}: ${fmt(item.others)}"></i>`;
  const self = item.groups.SELF.avg;
  const link = self != null && item.others != null
    ? `<i class="dot-link" style="left:${x(Math.min(self, item.others))}%;width:${Math.abs(x(self) - x(item.others))}%"></i>` : "";
  return `<div class="dp-row"><span class="dp-l">${esc(label)}</span>
    <span class="dp-track"><i class="dp-band" style="left:${x(3.2)}%;width:${x(4.2) - x(3.2)}%"></i>${link}${others}${marks}</span>
    <span class="dp-f">${findingChip(item.finding)}</span></div>`;
}

function compareTable(items, labelOf) {
  return `<div class="tscroll"><table class="tbl ts-tbl"><thead><tr><th></th>
    ${GROUPS.map((g) => `<th class="num"><i class="sw dot-${g.toLowerCase()}"></i> ${esc(t("ts.group." + g))}</th>`).join("")}
    <th class="num">${esc(t("ts.others"))}</th><th class="num">${esc(t("ts.gap"))}</th><th class="num hide-sm">${esc(t("ts.range"))}</th><th></th></tr></thead>
    <tbody>${items.map((it) => `<tr><td>${esc(labelOf(it))}</td>
      ${GROUPS.map((g) => `<td class="num">${fmt(it.groups[g].avg)}${it.groups[g].n > 1 ? `<small class="sub">n=${it.groups[g].n}${it.groups[g].sd != null ? " · ±" + fmt(it.groups[g].sd) : ""}</small>` : ""}</td>`).join("")}
      <td class="num"><b>${fmt(it.others)}</b></td>${gapCell(it.gap)}<td class="num hide-sm">${fmt(it.range)}</td><td>${findingChip(it.finding)}</td></tr>`).join("")}
    </tbody></table></div>`;
}

export async function renderThreeSixty(main, [id], ctx) {
  const cyc = cycleChoice[id] || "";
  const d = await get(`/api/employees/${id}/360` + (cyc ? "?cycle_id=" + cyc : ""));
  const e = d.employee;
  const head = `<div class="page-head"><div><a class="back" href="#/employee/${e.id}">← ${esc(t("profile.title"))}</a>
      <h1>${esc(e.full_name)} · ${esc(t("ts.title"))}</h1>
      <p class="meta-line">${esc(t("position." + e.position_code))} · ${esc(e.outlet_name)} · ${esc(t("department." + e.department_code))}</p></div>
      ${d.cycles.length ? `<div class="filters"><label>${esc(t("common.cycle"))}<select id="cyc" class="input">${options(d.cycles.map((c) => ({
        value: c.id, label: `${cycleLabel(c)} (${GROUPS.reduce((n, g) => n + (c["n_" + g.toLowerCase()] || 0), 0)})` })), d.cycle_id, null, { placeholder: false })}</select></label></div>` : ""}</div>`;
  if (!d.cycles.length) { main.innerHTML = head + `<p class="card muted pad">${esc(t("ts.none"))}</p>`; return; }

  const qText = (q) => `${q.code} · ${t("q." + q.code)}`;
  const byCode = Object.fromEntries(d.questions.map((q) => [q.code, q]));
  const al = d.alignment;
  const gc = d.group_counts;
  const thr = d.settings.gap_threshold.toFixed(1);
  const findingList = (f) => {
    const codes = d.findings[f];
    return `<div class="fl fl-${f.toLowerCase()}"><h3>${findingChip(f)} <span class="muted small">${esc(t("find." + f + ".desc", { gap: thr }))}</span></h3>
      ${codes.length ? `<ul>${codes.map((c) => { const q = byCode[c]; return `<li><span class="qc">${c}</span>${esc(t("q." + c))}
        <span class="fl-v">${esc(t("ts.group." + "SELF"))} ${fmt(q.groups.SELF.avg)} · ${esc(t("ts.others"))} ${fmt(q.others)}</span></li>`; }).join("")}</ul>`
        : `<p class="muted small">${esc(t("ts.no_items"))}</p>`}</div>`;
  };
  const sections = [...new Set(d.questions.map((q) => q.section))];

  main.innerHTML = head + `
    ${!gc.SELF ? `<p class="card warn">${esc(t("ts.missing_self"))}</p>` : ""}
    <div class="kpis">
      ${GROUPS.map((g) => `<div class="kpi"><span><i class="sw dot-${g.toLowerCase()}"></i> ${esc(t("ts.group." + g))}</span><b>${gc[g]}</b><small>${esc(t("ts.raters"))}</small></div>`).join("")}
      <div class="kpi kpi-align kpi-al-${(al.band || "none").toLowerCase()}"><span>${esc(t("ts.alignment"))}</span>
        <b>${al.score ?? "–"}<small>/100</small></b><small>${al.band ? esc(t("ts.band." + al.band)) : ""}</small></div>
      <div class="kpi kpi-r2"><span>${esc(t("find.BLIND_SPOT"))}</span><b>${d.findings.BLIND_SPOT.length}</b></div>
      <div class="kpi kpi-g2"><span>${esc(t("find.HIDDEN_STRENGTH"))}</span><b>${d.findings.HIDDEN_STRENGTH.length}</b></div>
    </div>
    <div class="grid2 grid-wide">
      <section class="card"><h2>${esc(t("ts.compare"))}</h2>
        <div class="legend">${GROUPS.map((g) => `<span><i class="sw dot-${g.toLowerCase()}"></i>${esc(t("ts.group." + g))}</span>`).join("")}
          <span><i class="sw sw-others"></i>${esc(t("ts.others"))}</span></div>
        <div class="dp">${d.talent.map((it) => dotRow(t("talent." + it.code), it)).join("")}</div>
        <div class="dp dp-sep">${d.culture.map((it) => dotRow(t("dim." + it.code), it)).join("")}</div>
        <div class="dp-axis"><span>1</span><span>2</span><span>3</span><span>4</span><span>5</span></div>
      </section>
      <section class="card"><h2>${esc(t("ts.findings"))}</h2>
        <p class="muted small">${esc(t("ts.alignment.sub", { n: al.items, gap: fmt(al.mean_abs_gap) }))}</p>
        <div class="al-sec">${Object.entries(d.alignment_by_section).map(([s, v]) => `<span>${esc(t("section." + s))}: <b>${v ?? "–"}</b></span>`).join("")}</div>
        ${["BLIND_SPOT", "HIDDEN_STRENGTH", "AGREED_STRENGTH", "AGREED_DEVELOPMENT"].map(findingList).join("")}
      </section>
    </div>
    <section class="card"><h2>${esc(t("ts.dimensions"))}</h2>
      ${compareTable(d.talent, (it) => t("talent." + it.code))}
      <h3>${esc(t("report.culture"))}</h3>${compareTable(d.culture, (it) => t("dim." + it.code))}</section>
    <section class="card"><h2>${esc(t("ts.questions"))}</h2>
      ${sections.map((s) => `<h3 class="sec-h">${esc(t("section.letter." + s))} · ${esc(t("section." + s))}</h3>
        <div class="tscroll"><table class="tbl ts-tbl"><thead><tr><th>${esc(t("ts.question"))}</th>
          ${d.raters.map((r) => `<th class="num rater-h" title="${esc(raterLabel(r))}"><i class="sw dot-${r.group.toLowerCase()}"></i>${esc(t("ts.short." + r.group))}${r.group === "PEER" || r.group === "DIRECT_REPORT" ? r.index : ""}</th>`).join("")}
          <th class="num">${esc(t("ts.others"))}</th><th class="num">${esc(t("ts.gap"))}</th><th></th></tr></thead><tbody>
          ${d.questions.filter((q) => q.section === s).map((q) => `<tr><td class="qcell"><span class="qc">${q.code}</span>${esc(t("q." + q.code))}</td>
            ${d.raters.map((r) => { const v = q.ratings[r.assessment_id]; return `<td class="num"><span class="rv rv-${v || "x"}">${v ? esc(v === "NO" ? t("rating.short.NO") : v) : "·"}</span></td>`; }).join("")}
            <td class="num"><b>${fmt(q.others)}</b></td>${gapCell(q.gap)}<td>${findingChip(q.finding)}</td></tr>`).join("")}
        </tbody></table></div>`).join("")}
    </section>
    <section class="card"><h2>${esc(t("ts.individual"))}</h2><div class="tscroll"><table class="tbl"><thead><tr>
      <th>${esc(t("common.reviewer"))}</th><th class="num">${esc(t("talent.mindset"))}</th><th class="num">${esc(t("talent.passion"))}</th>
      <th class="num">${esc(t("talent.ability"))}</th><th>${esc(t("report.nine_box"))}</th><th class="hide-sm">${esc(t("common.submitted"))}</th></tr></thead><tbody>
      ${d.raters.map((r) => `<tr><td><i class="sw dot-${r.group.toLowerCase()}"></i> <a href="#/assessment/${r.assessment_id}">${esc(raterLabel(r))}</a></td>
        <td class="num">${fmt(r.scores.mindset)}</td><td class="num">${fmt(r.scores.passion)}</td><td class="num">${fmt(r.scores.ability)}</td>
        <td>${boxChip(r.box_code)}</td><td class="hide-sm nowrap">${esc((r.submitted_at || "").slice(0, 10))}</td></tr>`).join("")}
      </tbody></table></div>
      <p class="note">${esc(t("ts.method", { gap: thr }))}${d.subject_view ? " " + esc(t("ts.anon_note")) : ""}</p></section>`;

  const sel = main.querySelector("#cyc");
  if (sel) sel.onchange = () => { cycleChoice[id] = sel.value; renderThreeSixty(main, [id], ctx); };
}
