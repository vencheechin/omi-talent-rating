// Small rendering helpers shared by all views.
import { t, has } from "./i18n.js?v=ae94c159d58f";

export const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// Scores display to 1 decimal place (stored and classified at 2 decimals)
export const fmt = (v, d = 1) => (v === null || v === undefined ? "–" : Number(v).toFixed(d));

// Score bands for display (HQ 17 Dec 2026): 1–1.9 Low, 2–2.9 Mid-Low, 3–3.9 Mid, 4–4.9 Mid-High, 5 High.
// Unrounded value decides the band. The Nine Box keeps its own approved thresholds (levelOf).
export function bandOf(v) {
  if (v === null || v === undefined) return null;
  return v >= 5 ? "HIGH" : v >= 4 ? "MID_HIGH" : v >= 3 ? "MID" : v >= 2 ? "MID_LOW" : "LOW";
}
export const bandChip = (v) => { const b = bandOf(v); return b ? `<span class="band band-${b.toLowerCase()}" title="${esc(t("band.title"))}">${esc(t("band." + b))}</span>` : ""; };
// Score, or "Insufficient Data" when there is nothing to average (all N/O)
export const fmtOr = (v, d = 1) => (v === null || v === undefined ? `<span class="insuff">${esc(t("insufficient"))}</span>` : Number(v).toFixed(d));

export function levelOf(v) {
  if (v === null || v === undefined) return null;
  const s = v;   // unrounded
  return s >= 4.2 ? "HIGH" : s >= 3 ? "MEDIUM" : "LOW";
}

export const BOX_GRID = [
  ["CORE_TALENT", "POTENTIAL_STOCK", "SEEDLING"].reverse(),
  ["MAIN_FORCE", "RELIABLE_MEMBER", "LEARNER"].reverse(),
  ["HIGH_RISK_TALENT", "CLOCK_IN_GROUP", "MISMATCH_TALENT"].reverse(),
]; // rows: Mindset High→Low; columns: Ability Low→High

export const BOX_ORDER = ["CORE_TALENT", "POTENTIAL_STOCK", "MAIN_FORCE", "SEEDLING", "RELIABLE_MEMBER",
  "HIGH_RISK_TALENT", "LEARNER", "CLOCK_IN_GROUP", "MISMATCH_TALENT"];

export const boxTone = (b) => ({
  CORE_TALENT: "g3", POTENTIAL_STOCK: "g2", MAIN_FORCE: "g2", SEEDLING: "n2", RELIABLE_MEMBER: "n1",
  LEARNER: "n2", HIGH_RISK_TALENT: "r2", CLOCK_IN_GROUP: "r1", MISMATCH_TALENT: "r3",
}[b] || "n0");

export const boxChip = (b) => b
  ? `<span class="chip tone-${boxTone(b)}">${esc(t("box." + b))}</span>`
  : `<span class="chip tone-n0">${esc(t("box.none"))}</span>`;

export const levelChip = (lv) => lv ? `<span class="lvl lvl-${lv.toLowerCase()}">${esc(t("level." + lv))}</span>` : "";

export function options(list, selected, labelFn, { placeholder = true } = {}) {
  const ph = placeholder ? `<option value="">${esc(t("common.select"))}</option>` : "";
  return ph + list.map((v) => {
    const val = typeof v === "object" ? v.value : v;
    const lab = typeof v === "object" ? v.label : labelFn(v);
    return `<option value="${esc(val)}"${String(val) === String(selected ?? "") ? " selected" : ""}>${esc(lab)}</option>`;
  }).join("");
}

/** Job title from the org chart (CEO, COO, CMO) when there is one, otherwise the position. */
export const posLabel = (e) => (e.job_title ? t("title." + e.job_title) : t("position." + e.position_code));

export const cycleLabel = (c) => `${c.year} ${t("period." + c.period)}`;

export function nineBoxGrid(active, counts) {
  // 3×3 grid, Mindset on the vertical axis, Ability on the horizontal axis
  const lv = ["HIGH", "MEDIUM", "LOW"];
  let cells = "";
  BOX_GRID.forEach((row, ri) => row.forEach((b) => {
    const n = counts ? counts[b] || 0 : null;
    // V3.1 6.4: the Low Mindset row is the Danger Zone (a warning only: no automatic employment action)
    cells += `<div class="nb-cell tone-${boxTone(b)}${ri === 2 ? " nb-danger" : ""}${active === b ? " is-active" : ""}${counts && !n ? " is-empty" : ""}">
      <span class="nb-name">${esc(t("box." + b))}</span>${counts ? `<span class="nb-n">${n}</span>` : ""}</div>`;
  }));
  return `<div class="nb">
    <div class="nb-y"><span>${esc(t("box.axis_y"))} →</span></div>
    <div class="nb-ylv">${lv.map((l) => `<span>${esc(t("level." + l))}</span>`).join("")}</div>
    <div class="nb-grid">${cells}<span class="nb-danger-tag" title="${esc(t("nb.danger_note"))}">⚠ ${esc(t("nb.danger"))}</span></div>
    <div></div><div></div>
    <div class="nb-xlv">${[...lv].reverse().map((l) => `<span>${esc(t("level." + l))}</span>`).join("")}</div>
    <div></div><div></div><div class="nb-x">${esc(t("box.axis_x"))} →</div>
  </div>`;
}

export function toast(msg, kind = "ok") {
  const el = document.createElement("div");
  el.className = "toast toast-" + kind;
  el.setAttribute("role", "status");
  el.textContent = msg;
  document.body.appendChild(el);
  setTimeout(() => el.classList.add("out"), 2600);
  setTimeout(() => el.remove(), 3100);
}

// Label under a person's name: their job title (CEO, COO, CMO) if they have one, else their system role
export const roleLabel = (u) => u.job_title ? t("title.short." + u.job_title) : t("role." + u.role);

export function errMsg(e) {
  const code = e && e.body && e.body.error;
  if (e && e.status === 0) return t("err.network");
  if (code === "validation") return t("err.validation");
  if (code && t("err." + code) !== "err." + code) return t("err." + code);
  if (e && e.status === 403) return t("err.forbidden");
  return t("err.server");
}

/** Searchable employee dropdown ("dropdown with automatic search"). */
export function combobox(root, { items, value, onChange, labelOf, subOf }) {
  const id = "cb" + Math.random().toString(36).slice(2, 8);
  const cur = items.find((i) => String(i.id) === String(value));
  root.innerHTML = `<div class="cb">
    <input id="${id}" class="input cb-input" type="text" role="combobox" aria-expanded="false" aria-controls="${id}-list"
      autocomplete="off" placeholder="${esc(t("common.search_employee"))}" value="${esc(cur ? labelOf(cur) : "")}">
    <ul class="cb-list" id="${id}-list" role="listbox" hidden></ul></div>`;
  const input = root.querySelector("input");
  const list = root.querySelector("ul");
  let hi = 0, shown = [];
  const render = () => {
    const q = input.value.trim().toLowerCase();
    shown = items.filter((i) => !q || (labelOf(i) + " " + (subOf ? subOf(i) : "")).toLowerCase().includes(q)).slice(0, 50);
    hi = Math.min(hi, Math.max(shown.length - 1, 0));
    list.innerHTML = shown.length
      ? shown.map((i, n) => `<li role="option" data-id="${esc(i.id)}" class="${n === hi ? "hi" : ""}" aria-selected="${n === hi}">
          <b>${esc(labelOf(i))}</b>${subOf ? `<small>${esc(subOf(i))}</small>` : ""}</li>`).join("")
      : `<li class="cb-empty">${esc(t("common.no_match"))}</li>`;
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
  };
  const close = () => { list.hidden = true; input.setAttribute("aria-expanded", "false"); };
  const pick = (item) => { value = item.id; input.value = labelOf(item); close(); onChange(item); };
  input.addEventListener("focus", () => { input.select(); render(); });
  input.addEventListener("input", () => { hi = 0; render(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { hi = Math.min(hi + 1, shown.length - 1); render(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { hi = Math.max(hi - 1, 0); render(); e.preventDefault(); }
    else if (e.key === "Enter" && !list.hidden && shown[hi]) { pick(shown[hi]); e.preventDefault(); }
    else if (e.key === "Escape") close();
  });
  list.addEventListener("mousedown", (e) => {
    const li = e.target.closest("li[data-id]");
    if (li) { e.preventDefault(); pick(items.find((i) => String(i.id) === li.dataset.id)); }
  });
  input.addEventListener("blur", () => setTimeout(() => {
    close();
    const sel = items.find((i) => String(i.id) === String(value));
    if (!input.value.trim()) { value = null; onChange(null); }
    else if (sel && input.value !== labelOf(sel)) input.value = labelOf(sel);
  }, 120));
  return { setValue(v) { value = v; } };
}

// Strength & Development Framework V2.0: label of a competency ID (M01…A06); older records keep their dim.* label
export const compLabel = (c) => (!c ? "–" : has("comp." + c) ? t("comp." + c) : t("dim." + c));
export const compGroupOf = (meta, c) => ((meta.competency_groups || []).find((g) => g.items.includes(c)) || {}).code || "";
// Two-step picker: category, then only that category's competencies. The stored value is the competency ID.
export function compPicker(id, value, meta, invalid) {
  const g = compGroupOf(meta, value);
  const groups = meta.competency_groups || [];
  const items = (groups.find((x) => x.code === g) || { items: [] }).items;
  return `<div class="comp-pick" data-comp="${id}">
    <select class="input" data-comp-group="${id}" aria-label="${esc(t("comp.step1"))}"${invalid && !g ? ' aria-invalid="true"' : ""}>
      <option value="">${esc(t("comp.step1"))}</option>
      ${groups.map((x) => `<option value="${x.code}"${x.code === g ? " selected" : ""}>${esc(t("comp.group." + x.code))}</option>`).join("")}</select>
    <select class="input" id="${id}" aria-label="${esc(t("comp.step2"))}"${g ? "" : " disabled"}${invalid ? ' aria-invalid="true"' : ""}>
      <option value="">${esc(t(g ? "comp.step2" : "comp.step2_first"))}</option>
      ${items.map((c) => `<option value="${c}"${c === value ? " selected" : ""}>${esc(t("comp." + c))}</option>`).join("")}</select></div>`;
}
// Wire a picker: changing the category refills the competency list; returns the chosen ID through onPick
export function wireCompPicker(root, id, meta, onPick) {
  const gSel = root.querySelector(`[data-comp-group="${id}"]`), cSel = root.querySelector("#" + id);
  if (!gSel || !cSel) return;
  gSel.addEventListener("change", () => {
    const items = ((meta.competency_groups || []).find((x) => x.code === gSel.value) || { items: [] }).items;
    cSel.innerHTML = `<option value="">${esc(t(gSel.value ? "comp.step2" : "comp.step2_first"))}</option>` +
      items.map((c) => `<option value="${c}">${esc(t("comp." + c))}</option>`).join("");
    cSel.disabled = !gSel.value;
    gSel.removeAttribute("aria-invalid");
    onPick("");
    if (gSel.value) cSel.focus();
  });
  cSel.addEventListener("change", () => { cSel.removeAttribute("aria-invalid"); onPick(cSel.value); });
}
// Grouped <select> options (optgroups) for compact single selects (development plans)
export const compOptions = (meta, value) => `<option value="">—</option>` + (meta.competency_groups || []).map((g) =>
  `<optgroup label="${esc(t("comp.group." + g.code))}">${g.items.map((c) => `<option value="${c}"${c === value ? " selected" : ""}>${esc(t("comp." + c))}</option>`).join("")}</optgroup>`).join("");
