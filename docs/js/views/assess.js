// Assessment Setup + questionnaire. All inputs are dropdowns except two 200-char text fields.
import { t } from "../i18n.js?v=d842dc8688a3";
import { get, post } from "../api.js?v=d842dc8688a3";
import { esc, options, combobox, toast, errMsg, boxChip, nineBoxGrid, fmt, levelChip } from "../ui.js?v=d842dc8688a3";
import { scoreTiles, gateAndRisk } from "./assessments.js?v=d842dc8688a3";

let state = null;
let employees = null;
let employeesFor = null;
let previewData = null;
let previewTimer = null;

function currentPeriod() {
  const d = new Date();
  return { year: d.getFullYear(), period: "Q" + (Math.floor(d.getMonth() / 3) + 1) };
}

function fresh() {
  const cp = currentPeriod();
  return { employee_id: null, outlet_id: "", department_id: "", position_code: "", reviewer_type: "",
    period: cp.period, year: cp.year, answers: {}, biggest_strength: "", biggest_development: "",
    outstanding_example: "", development_example: "", errors: {}, submitting: false,
    growth: { wealth: {}, skills: [], core_skill: "", current_level: "", target_level: "", priority_wealth: "", priority_skill: "" } };
}

// Section 2.0 role set: job title first (COO, CMO), then position (same rule as the server)
function roleSet(meta) {
  const emp = employees && employees.find((e) => e.id === state.employee_id);
  return (emp && meta.role_sets.by_title[emp.job_title]) || meta.role_sets.by_position[state.position_code] || null;
}

function visibleSections(meta) {
  const rs = roleSet(meta);
  return meta.sections.filter((s) => s.rule === "ALL" || (rs && s.rule === "ROLE:" + rs));
}

export async function renderForm(main, _p, ctx) {
  const { meta, me } = ctx;
  if (!state) state = fresh();
  if (!employees || employeesFor !== me.id) {
    employees = await get("/api/employees?assessable=1");
    employeesFor = me.id;
  }
  const emp = employees.find((e) => e.id === state.employee_id);
  const allowedTypes = emp ? emp.reviewer_types : [];
  if (emp && !allowedTypes.includes(state.reviewer_type)) state.reviewer_type = allowedTypes.length === 1 ? allowedTypes[0] : "";
  const err = (f) => state.errors[f] ? ` aria-invalid="true"` : "";
  const errTxt = (f) => state.errors[f] ? `<span class="field-err">${esc(t("form.required"))}</span>` : "";
  const field = (id, label, control) => `<label class="field${state.errors[id] ? " has-err" : ""}" for="${id}"><span>${esc(label)}</span>${control}${errTxt(id)}</label>`;

  main.innerHTML = `<div class="page-head"><h1>${esc(t("setup.title"))}</h1>${ctx.langSwitch()}</div>
  <div class="assess">
    <form id="f" class="assess-form" novalidate>
      <section class="card">
        <h2><span class="step">1</span>${esc(t("setup.step1"))}</h2>
        <div class="fgrid">
          <div class="field span2${state.errors.employee_id ? " has-err" : ""}"><span>${esc(t("common.employee_name"))}</span><div id="emp"></div>${errTxt("employee_id")}</div>
          ${field("outlet_id", t("common.outlet"), `<select id="outlet_id" class="input"${err("outlet_id")}>${options(meta.outlets.map((o) => ({ value: o.id, label: o.name })), state.outlet_id)}</select>`)}
          ${field("department_id", t("common.department"), `<select id="department_id" class="input"${err("department_id")}>${options(meta.departments.map((d) => ({ value: d.id, label: t("department." + d.code) })), state.department_id)}</select>`)}
          ${field("position_code", t("common.position"), `<select id="position_code" class="input"${err("position_code")}>${options(meta.positions.map((p) => p.code), state.position_code, (c) => t("position." + c))}</select>`)}
          ${field("reviewer_type", t("common.reviewer_type"), `<select id="reviewer_type" class="input"${err("reviewer_type")}${emp ? "" : " disabled"}>${options(allowedTypes, state.reviewer_type, (c) => t("reviewer." + c))}</select>`)}
          ${field("period", t("common.period"), `<select id="period" class="input">${options(meta.periods, state.period, (c) => t("period." + c), { placeholder: false })}</select>`)}
          ${field("year", t("common.year"), `<select id="year" class="input">${options(meta.years, state.year, (y) => y, { placeholder: false })}</select>`)}
        </div>
      </section>
      <div id="qs"></div>
    </form>
    <aside class="assess-side"><div class="card sticky" id="preview"></div></aside>
  </div>`;

  combobox(main.querySelector("#emp"), {
    items: employees, value: state.employee_id,
    labelOf: (e) => e.full_name,
    subOf: (e) => `${e.employee_no} · ${t("position." + e.position_code)} · ${e.outlet_name}`,
    onChange: (e) => {
      if ((e && e.id) === state.employee_id) return;
      state.employee_id = e ? e.id : null;
      if (e) {   // pre-fill organisation fields from the employee record (still editable)
        state.outlet_id = e.outlet_id; state.department_id = e.department_id; state.position_code = e.position_code;
        state.reviewer_type = e.reviewer_types.includes("MANAGER") ? "MANAGER" : e.reviewer_types[0] || "";
      }
      delete state.errors.employee_id;
      renderForm(main, _p, ctx);
      schedulePreview(main);
    },
  });
  for (const id of ["outlet_id", "department_id", "position_code", "reviewer_type", "period", "year"]) {
    main.querySelector("#" + id).addEventListener("change", (e) => {
      state[id] = id === "outlet_id" || id === "department_id" || id === "year" ? (e.target.value ? Number(e.target.value) : "") : e.target.value;
      delete state.errors[id];
      if (id === "position_code") { renderQuestions(main, ctx); schedulePreview(main); }
      if (id === "reviewer_type") renderQuestions(main, ctx);   // Section 3.0 appears for Self only
      e.target.removeAttribute("aria-invalid");
      e.target.closest(".field").classList.remove("has-err");
    });
  }
  renderQuestions(main, ctx);
  renderPreview(main, ctx);
  if (!previewData) schedulePreview(main, ctx);
}

function renderQuestions(main, ctx) {
  const { meta } = ctx;
  const secs = visibleSections(meta);
  // Five buttons, 1 on the left to 5 on the right, plus a separate N/O (Not Observed)
  const SCALE = ["1", "2", "3", "4", "5"];
  const ratingOpts = (q) => {
    const btn = (c) => `<label class="rb rb-${c}${state.answers[q] === c ? " on" : ""}" title="${esc(t("rating." + c))}">
        <input type="radio" name="q_${q}" value="${c}" data-q="${q}"${state.answers[q] === c ? " checked" : ""}>
        <span>${c === "NO" ? esc(t("rating.short.NO")) : c}</span></label>`;
    return `<div class="rate-btns" role="radiogroup" id="q_${q}" aria-labelledby="ql_${q}"${state.errors["q." + q] ? ' aria-invalid="true"' : ""}>
      <div class="rb-scale">${SCALE.map(btn).join("")}</div>${btn("NO")}</div>`;
  };
  // Mindset / Passion / Ability: HQ's High-Medium-Low criteria. Other sections: the generic 1-5 guide.
  const CRIT = ["MINDSET", "PASSION", "ABILITY"];
  const LV = [["HIGH", "5"], ["MEDIUM", "4"], ["LOW", "1"]];
  const critGuide = (code) => `<div class="how crit"><p>${esc(t("crit.how"))}</p>
      <div class="crit-grid">${LV.map(([lv, key]) => `<div class="crit-col crit-${lv}">
        <h4><span class="rb-key rb-${key}">${esc(t("crit.score." + lv))}</span>${esc(t("crit." + lv))} · ${esc(t(`crit.${code}.${lv}.title`))}</h4>
        <ul>${t(`crit.${code}.${lv}.items`).split("|").map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>`).join("")}</div></div>`;
  const guideFor = (code) => (CRIT.includes(code) ? critGuide(code) : scaleGuide);
  const scaleGuide = `<div class="how"><p>${esc(t("form.how_to_rate"))}</p>
      <ol class="how-scale">${["1", "2", "3", "4", "5", "NO"].map((c) => `<li><b class="rb-key rb-${c}">${c === "NO" ? esc(t("rating.short.NO")) : c}</b>
        ${esc(t("rating." + c).replace(/^[^—]*—\s*/, ""))}</li>`).join("")}</ol></div>`;
  const total = secs.reduce((n, s) => n + s.questions.length, 0);
  const done = secs.reduce((n, s) => n + s.questions.filter((q) => state.answers[q]).length, 0);
  const strength = (id, label) => `<label class="field${state.errors[id] ? " has-err" : ""}" for="${id}"><span>${esc(label)} *</span>
      <select id="${id}" class="input"${state.errors[id] ? ' aria-invalid="true"' : ""}>${options(meta.strength_options, state[id], (c) => t("dim." + c))}</select>
      ${state.errors[id] ? `<span class="field-err">${esc(t("form.required"))}</span>` : ""}</label>`;
  const text = (id, label) => `<label class="field" for="${id}"><span>${esc(label)} <small class="muted">(${esc(t("form.optional"))})</small></span>
      <textarea id="${id}" class="input" rows="2" maxlength="${meta.text_max}">${esc(state[id])}</textarea>
      <small class="count" id="${id}_n">${esc(t("form.chars", { n: state[id].length, max: meta.text_max }))}</small></label>`;
  const missing = Object.keys(state.errors).length;
  main.querySelector("#qs").innerHTML = `
    <section class="card">
      <h2><span class="step">2</span>${esc(t("setup.step2"))} <span class="progress" id="prog">${esc(t("form.progress", { done, total }))}</span></h2>
      ${state.reviewer_type && state.reviewer_type !== "SELF" ? `<p class="anon-note ${meta.anonymous_groups.includes(state.reviewer_type) ? "anon" : "named"}">
        ${esc(t(meta.anonymous_groups.includes(state.reviewer_type) ? "form.anon_yes" : "form.anon_no"))}</p>` : ""}
      <div class="layer-h"><span class="step step-h">1.0</span><div><b>${esc(t("layer.1"))}</b><small>${esc(t("layer.1.note"))}</small></div></div>
      ${secs.map((s, i) => `${s.rule !== "ALL" ? `<div class="layer-h layer-2"><span class="step step-h">2.0</span><div><b>${esc(t("layer.2"))}</b><small>${esc(t("layer.2.note"))}</small></div></div>` : ""}
      <fieldset class="sec sec-${s.code.toLowerCase()}">
        <legend class="sec-title">${s.rule === "ALL" ? `${i + 1}. ` : `${esc(t("section.letter." + s.code))} `}${esc(t("section." + s.code))}</legend>
        ${guideFor(s.code)}
        ${s.rule !== "ALL" ? `<p class="cond">${esc(t("form.shown_role", { role: t("roleset." + s.rule.slice(5)) }))}</p>` : ""}
        ${s.questions.map((q) => `<div class="qrow${state.errors["q." + q] ? " has-err" : ""}">
          <span class="qlabel" id="ql_${q}"><span class="qc">${q}</span>${esc(t("q." + q))}</span>${ratingOpts(q)}</div>`).join("")}
      </fieldset>`).join("")}
    </section>
    ${state.reviewer_type === "SELF" ? growthSection(meta) : ""}
    <section class="card">
      <h2><span class="step">${state.reviewer_type === "SELF" ? 4 : 3}</span>${esc(t("setup.step3"))}</h2>
      <div class="fgrid">${strength("biggest_strength", t("form.biggest_strength"))}${strength("biggest_development", t("form.biggest_development"))}</div>
      ${text("outstanding_example", t("form.outstanding_example"))}
      ${text("development_example", t("form.development_example"))}
      ${missing ? `<p class="form-err" role="alert">${esc(t("form.missing", { n: missing }))}</p>` : ""}
      <div class="actions"><button type="submit" class="btn btn-lg" id="submit"${state.submitting ? " disabled" : ""}>
        ${esc(state.submitting ? t("form.submitting") : t("form.submit"))}</button></div>
    </section>`;

  const qs = main.querySelector("#qs");
  qs.querySelectorAll(".rate-btns input[type=radio]").forEach((sel) => sel.addEventListener("change", () => {
    const q = sel.dataset.q;
    state.answers[q] = sel.value;
    const group = sel.closest(".rate-btns");
    group.querySelectorAll(".rb").forEach((l) => l.classList.toggle("on", l.contains(sel)));
    delete state.errors["q." + q];
    group.removeAttribute("aria-invalid");
    sel.closest(".qrow").classList.remove("has-err");
    const vs = visibleSections(meta);
    const tot = vs.reduce((n, s) => n + s.questions.length, 0);
    const dn = vs.reduce((n, s) => n + s.questions.filter((x) => state.answers[x]).length, 0);
    qs.querySelector("#prog").textContent = t("form.progress", { done: dn, total: tot });
    schedulePreview(main, ctx);
  }));
  for (const id of ["biggest_strength", "biggest_development"]) {
    qs.querySelector("#" + id).addEventListener("change", (e) => { state[id] = e.target.value; delete state.errors[id]; });
  }
  for (const id of ["outstanding_example", "development_example"]) {
    qs.querySelector("#" + id).addEventListener("input", (e) => {
      state[id] = e.target.value.slice(0, meta.text_max);
      qs.querySelector("#" + id + "_n").textContent = t("form.chars", { n: state[id].length, max: meta.text_max });
    });
  }
  main.querySelector("#f").onsubmit = (e) => { e.preventDefault(); submit(main, ctx); };
  bindGrowth(qs, meta);
}

// ---------------------------------------------------------------- Section 3.0 (Self only)
function growthSection(meta) {
  const G = meta.growth, g = state.growth;
  const err = (k) => state.errors["g." + k] ? ' aria-invalid="true"' : "";
  const sel = (key, list, val, label) => `<select class="input" data-g="${key}"${err(key)}>${options(list, val, label)}</select>`;
  const wealthRows = G.wealth.map((w) => {
    const row = g.wealth[w] || {};
    const ex = G.wealth_examples[w].map((x) => t("wex." + x)).join(" · ");
    return `<div class="wrow"><div class="wname"><b>${esc(t("wealth." + w))}</b><small>${esc(t("h.examples"))} ${esc(ex)}</small></div>
      <label class="field"><span>${esc(t("h.satisfaction"))}</span>${sel(w + ".satisfaction", G.satisfaction, row.satisfaction, (c) => t("sat." + c))}</label>
      <label class="field"><span>${esc(t("h.progress"))}</span>${sel(w + ".progress", G.progress, row.progress, (c) => t("prog." + c))}</label>
      <label class="field"><span>${esc(t("h.priority"))}</span>${sel(w + ".priority", G.priority, row.priority, (c) => t("prio." + c))}</label></div>`;
  }).join("");
  const field = (key, label, list, lab) => `<label class="field${state.errors["g." + key] ? " has-err" : ""}"><span>${esc(label)}</span>${sel(key, list, g[key], lab)}</label>`;
  return `<section class="card growth-card">
    <h2><span class="step step-h">3.0</span>${esc(t("h.section").replace(/^3\.0\s*/, ""))}</h2>
    <p class="hnote">${esc(t("h.section.note"))}</p>
    <h3>${esc(t("h.part1"))}</h3><div class="wealth">${wealthRows}</div>
    <h3>${esc(t("h.part2"))}</h3>
    <div class="fgrid">${field("core_skill", t("h.core_skill"), G.core_skills, (c) => t("skill." + c))}
      ${field("current_level", t("h.current_level"), G.levels, (c) => t("glevel." + c))}
      ${field("target_level", t("h.target_level"), G.levels, (c) => t("glevel." + c))}</div>
    <fieldset class="skills${state.errors["g.skills"] ? " has-err" : ""}"><legend>${esc(t("h.skills"))} <small id="skn">${esc(t("h.skills_count", { n: g.skills.length }))}</small></legend>
      ${G.dev_skills.map((c) => `<label class="chk"><input type="checkbox" value="${c}"${g.skills.includes(c) ? " checked" : ""}${!g.skills.includes(c) && g.skills.length >= G.dev_skills_max ? " disabled" : ""}> ${esc(t("skill." + c))}</label>`).join("")}
    </fieldset>
    <h3>${esc(t("h.part3"))}</h3>
    <div class="fgrid fgrid-2">${field("priority_wealth", t("h.priority_wealth"), G.wealth, (c) => t("wealth." + c))}
      ${field("priority_skill", t("h.priority_skill"), G.priority_skills, (c) => t("skill." + c))}</div>
  </section>`;
}

function bindGrowth(qs, meta) {
  const g = state.growth;
  qs.querySelectorAll("select[data-g]").forEach((el) => el.addEventListener("change", () => {
    const [a, b] = el.dataset.g.split(".");
    if (b) { g.wealth[a] = Object.assign({}, g.wealth[a], { [b]: el.value }); } else { g[a] = el.value; }
    delete state.errors["g." + el.dataset.g];
    el.removeAttribute("aria-invalid");
    const f = el.closest(".field"); if (f) f.classList.remove("has-err");
  }));
  const box = qs.querySelector(".skills");
  if (!box) return;
  box.addEventListener("change", () => {
    g.skills = [...box.querySelectorAll("input:checked")].map((i) => i.value);
    const full = g.skills.length >= meta.growth.dev_skills_max;
    box.querySelectorAll("input").forEach((i) => { i.disabled = !i.checked && full; });
    box.querySelector("#skn").textContent = t("h.skills_count", { n: g.skills.length });
    delete state.errors["g.skills"]; box.classList.remove("has-err");
  });
}

function schedulePreview(main, ctx) {
  clearTimeout(previewTimer);
  previewTimer = setTimeout(async () => {
    try {
      previewData = await post("/api/assessments/preview", { position_code: state.position_code, answers: state.answers });
      if (document.body.contains(main)) renderPreview(main, ctx);
    } catch (e) { /* preview is best-effort */ }
  }, 150);
}

function renderPreview(main) {
  const el = main.querySelector("#preview");
  if (!el) return;
  if (!previewData) { el.innerHTML = `<h2>${esc(t("preview.title"))}</h2><p class="muted">${esc(t("common.loading"))}</p>`; return; }
  const nb = previewData.nine_box;
  el.innerHTML = `<h2>${esc(t("preview.title"))}</h2><p class="muted small">${esc(t("preview.hint"))}</p>
    ${scoreTiles(previewData.talent)}
    <div class="pv-box">${boxChip(nb.box)}</div>
    ${nineBoxGrid(nb.box)}
    ${gateAndRisk({ core_gate_fail_reasons: nb.core_gate_fail_reasons, culture_risk_reasons: previewData.risk.reasons })}
    ${previewData.role ? `<div class="role-pv"><small>2.0 ${esc(t("layer.2"))} · ${esc(t("roleset." + previewData.role.role_set))}</small>
      <b>${fmt(previewData.role.score)}</b> ${previewData.role.score != null ? levelChip(previewData.role.level) : ""}
      <small class="muted">${esc(t("layer.2.short"))}</small></div>` : ""}`;
}

function validate(meta) {
  const e = {};
  for (const f of ["employee_id", "outlet_id", "department_id", "position_code", "reviewer_type", "biggest_strength", "biggest_development"]) {
    if (!state[f]) e[f] = "required";
  }
  for (const s of visibleSections(meta)) for (const q of s.questions) if (!state.answers[q]) e["q." + q] = "required";
  if (state.reviewer_type === "SELF") {
    const g = state.growth;
    for (const w of meta.growth.wealth) for (const k of ["satisfaction", "progress", "priority"]) {
      if (!(g.wealth[w] || {})[k]) e[`g.${w}.${k}`] = "required";
    }
    for (const k of ["core_skill", "current_level", "target_level", "priority_wealth", "priority_skill"]) if (!g[k]) e["g." + k] = "required";
  }
  return e;
}

async function submit(main, ctx) {
  const { meta } = ctx;
  state.errors = validate(meta);
  if (Object.keys(state.errors).length) {
    renderForm(main, [], ctx);
    const first = main.querySelector('[aria-invalid="true"], .has-err input');
    if (first) { first.scrollIntoView({ behavior: "smooth", block: "center" }); first.focus({ preventScroll: true }); }
    return;
  }
  const codes = new Set(visibleSections(meta).flatMap((s) => s.questions));
  const answers = Object.fromEntries(Object.entries(state.answers).filter(([q]) => codes.has(q)));
  state.submitting = true;
  renderQuestions(main, ctx);
  try {
    const body = Object.assign({}, state, { answers });
    delete body.errors; delete body.submitting;
    if (state.reviewer_type !== "SELF") delete body.growth;   // Section 3.0 is Self only
    const { id } = await post("/api/assessments", body);
    state = null; previewData = null;
    toast(t("form.success"));
    await ctx.refreshMeta();
    location.hash = "#/assessment/" + id;
  } catch (e) {
    state.submitting = false;
    if (e.body && e.body.errors) state.errors = e.body.errors;
    toast(errMsg(e), "err");
    renderForm(main, [], ctx);
  }
}
