// Dependency-free SVG / HTML charts.
import { esc, fmt, boxTone } from "./ui.js?v=2eb1fec72ff3";
import { t } from "./i18n.js?v=2eb1fec72ff3";

/** Multi-series line chart. series: [{key, label, values:[number|null]}], x: [label] */
export function lineChart(series, x, { min = 1, max = 5, height = 220, refLines = [3.2, 4.2] } = {}) {
  const W = 640, H = height, L = 34, R = 12, T = 12, B = 28;
  const iw = W - L - R, ih = H - T - B;
  const px = (i) => L + (x.length === 1 ? iw / 2 : (i * iw) / (x.length - 1));
  const py = (v) => T + ih - ((v - min) / (max - min)) * ih;
  const ticks = [];
  for (let v = min; v <= max + 1e-9; v += 1) ticks.push(v);
  const grid = ticks.map((v) => `<line x1="${L}" x2="${W - R}" y1="${py(v)}" y2="${py(v)}" class="gl"/>
    <text x="${L - 6}" y="${py(v) + 4}" class="ax" text-anchor="end">${v}</text>`).join("");
  const refs = refLines.map((v) => `<line x1="${L}" x2="${W - R}" y1="${py(v)}" y2="${py(v)}" class="ref"/>
    <text x="${W - R}" y="${py(v) - 3}" class="ax ref-t" text-anchor="end">${v.toFixed(1)}</text>`).join("");
  const step = Math.ceil(x.length / 8);
  const xs = x.map((l, i) => (i % step === 0 || i === x.length - 1)
    ? `<text x="${px(i)}" y="${H - 8}" class="ax" text-anchor="middle">${esc(l)}</text>` : "").join("");
  const lines = series.map((s, si) => {
    let d = "", pen = false;
    s.values.forEach((v, i) => {
      if (v === null || v === undefined) { pen = false; return; }
      d += (pen ? "L" : "M") + px(i).toFixed(1) + "," + py(v).toFixed(1);
      pen = true;
    });
    const dots = s.values.map((v, i) => v === null || v === undefined ? "" :
      `<circle cx="${px(i)}" cy="${py(v)}" r="3.5" class="s${si}"><title>${esc(s.label)} · ${esc(x[i])}: ${fmt(v)}</title></circle>`).join("");
    const lastI = s.values.map((v, i) => (v == null ? -1 : i)).reduce((a, b) => Math.max(a, b), -1);
    const end = lastI >= 0 && series.length <= 4
      ? `<text x="${px(lastI) - 6}" y="${py(s.values[lastI]) - 8}" class="end s${si}t" text-anchor="end">${fmt(s.values[lastI])}</text>` : "";
    return `<path d="${d}" class="ln s${si}"/>${dots}${end}`;
  }).join("");
  const legend = `<div class="legend">${series.map((s, si) => `<span><i class="sw s${si}"></i>${esc(s.label)}</span>`).join("")}</div>`;
  return `${legend}<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" preserveAspectRatio="xMidYMid meet">${grid}${refs}${xs}${lines}</svg>`;
}

/** Horizontal 100% stacked bars of Nine Box counts per group. */
export function stackedBars(groups, boxes, { onClickGroup } = {}) {
  const rows = groups.map((g) => {
    const n = boxes.reduce((a, b) => a + (g.counts[b] || 0), 0);
    const segs = boxes.map((b) => {
      const c = g.counts[b] || 0;
      if (!c) return "";
      const pct = (c / n) * 100;
      return `<span class="seg tone-${boxTone(b)}" style="width:${pct}%" title="${esc(t("box." + b))}: ${c} (${pct.toFixed(0)}%)">${pct >= 9 ? c : ""}</span>`;
    }).join("");
    return `<div class="sb-row"><div class="sb-label" title="${esc(g.label)}">${esc(g.label)}</div>
      <div class="sb-bar">${segs || ""}</div><div class="sb-n">${n}</div></div>`;
  }).join("");
  const legend = `<div class="legend">${boxes.map((b) => `<span><i class="sw tone-${boxTone(b)}"></i>${esc(t("box." + b))}</span>`).join("")}</div>`;
  return legend + `<div class="sb">${rows}</div>`;
}

/** Sequential colour for a 1–5 score (single hue, light → dark). */
/** Traffic-light bands, same colours as the 1–5 rating buttons (red = low, green = high).
 *  Band edges follow the talent thresholds: Low < 3.20, High >= 4.20. */
export const HEAT_BANDS = [[0, 2.5], [2.5, 3.2], [3.2, 3.7], [3.7, 4.2], [4.2, 5.01]];
export function heatBand(v) {
  return HEAT_BANDS.findIndex(([lo, hi]) => v >= lo && v < hi) + 1 || 5;
}
export function heat(v) {
  if (v === null || v === undefined) return "";
  return `data-band="${heatBand(v)}"`;
}
export function heatLegend() {
  const lab = (lo, hi, i) => (i === 0 ? `<${hi}` : i === HEAT_BANDS.length - 1 ? `≥${lo}` : `${lo}–${hi}`);
  return `<div class="hm-legend">${HEAT_BANDS.map(([lo, hi], i) =>
    `<span class="hm-key"><i class="hm-sw" data-band="${i + 1}"></i>${lab(lo.toFixed(1), hi.toFixed(1), i)}</span>`).join("")}</div>`;
}
