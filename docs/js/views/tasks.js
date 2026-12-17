// Employee Portal 4.2 / 4.3: my assessments (assignments only) and the step-by-step assessment.
// Steps: information → 1.0 → 2.0 (when the role has one) → 3.0 (Self only) → review & submit.
// Drafts are saved on the server. No score or Nine-Box is shown while answering.
import { t, has } from "../i18n.js?v=cbf60979863d";
import { get, put, post, onSessionChange } from "../api.js?v=cbf60979863d";
import { esc, options, toast, errMsg, posLabel, compPicker, wireCompPicker } from "../ui.js?v=cbf60979863d";
import { taskCard } from "./my.js?v=cbf60979863d";

let st = null;     // { task, step, answers, evidence, growth, ... }
onSessionChange(() => { st = null; });

const cyc = (r) => `${r.year} ${t("period." + r.period)}`;

export async function renderTasks(main) {
  const d = await get("/api/my/tasks");
  main.innerHTML = `<div class="page-head"><div><h1>${esc(t("v3.nav.tasks"))}</h1><p class="muted">${esc(t("v3.tasks.sub"))}</p></div></div>
    <section class="card"><h2>${esc(t("v3.tasks.pending"))} <span class="chip tone-n1">${d.pending.length}</span></h2>
      ${d.pending.length ? `<ul class="tasks">${d.pending.map(taskCard).join("")}</ul>` : `<p class="muted">${esc(t("v3.me.nothing"))}</p>`}</section>
    <section class="card"><h2>${esc(t("v3.tasks.done"))}</h2>
      ${d.completed.length ? `<div class="tscroll"><table class="tbl"><thead><tr><th>${esc(t("common.cycle"))}</th><th>${esc(t("common.employee_name"))}</th>
        <th>${esc(t("common.reviewer_type"))}</th><th></th></tr></thead><tbody>
        ${d.completed.map((x) => `<tr><td class="nowrap">${esc(cyc(x))}</td><td>${esc(x.reviewer_type === "SELF" ? t("v3.task.self") : x.employee_name)}</td>
          <td>${esc(t("reviewer." + x.reviewer_type))}</td><td>${x.assessment_id ? `<a href="#/assessment/${x.assessment_id}">${esc(t("v3.tasks.view"))}</a>` : ""}
          <span class="muted small">${esc(t("v3.tasks.readonly"))}</span></td></tr>`).join("")}</tbody></table></div>`
        : `<p class="muted">${esc(t("common.none"))}</p>`}</section>`;
}

function blankGrowth() {
  return { wealth: {}, skills: [], core_skill: "", current_level: "", target_level: "", priority_wealth: "", priority_skill: "" };
}

function steps() {
  const s = ["info", "l1"];
  if (st.task.sections.some((x) => x.layer === "2.0")) s.push("l2");
  if (st.task.growth) s.push("l3");
  s.push("review");
  return s;
}

export async function renderWizard(main, [id], ctx) {
  if (!st || st.task.id !== Number(id)) {
    let task;
    try {
      task = await get("/api/my/tasks/" + id);
    } catch (err) {
      if (err.status !== 404 && err.status !== 403) throw err;
      // A task link opens only for the reviewer it is assigned to (and demo data restarts with each new version)
      main.innerHTML = `<section class="card no-access"><h1>${esc(t("v3.task.missing"))}</h1>
        <p>${esc(t("v3.task.missing_why"))}</p>${ctx.me && ctx.me.demo ? `<p class="muted">${esc(t("v3.task.missing_demo"))}</p>` : ""}
        <p><a class="btn" href="#/tasks">${esc(t("v3.task.missing_go"))}</a></p></section>`;
      return;
    }
    const d = task.draft || {};
    st = { task, step: 0, answers: d.answers || {}, evidence: d.evidence || {}, growth: d.growth || blankGrowth(),
      biggest_strength: d.biggest_strength || "", biggest_development: d.biggest_development || "",
      outstanding_example: d.outstanding_example || "", development_example: d.development_example || "",
      errors: {}, saving: false, savedAt: task.draft_saved_at, help: false };
  }
  draw(main, ctx);
}

function draw(main, ctx) {
  const { task } = st;
  const S = steps();
  const cur = S[st.step];
  if (task.status !== "PENDING") {
    main.innerHTML = `<section class="card"><h1>${esc(t("v3.wiz.submitted"))}</h1><p>${esc(t("v3.tasks.readonly"))}</p>
      ${task.assessment_id ? `<a class="btn" href="#/assessment/${task.assessment_id}">${esc(t("v3.tasks.view"))}</a>` : ""}</section>`;
    return;
  }
  const label = { info: "v3.wiz.info", l1: "layer.1", l2: "layer.2", l3: "v3.wiz.l3", review: "v3.wiz.review" };
  const num = { info: "", l1: "1.0", l2: "2.0", l3: "3.0", review: "" };
  main.innerHTML = `<div class="page-head"><div><h1>${esc(task.reviewer_type === "SELF" ? t("v3.wiz.title_self") : t("v3.wiz.title", { name: task.employee_name }))}</h1>
      <p class="meta-line">${esc(t("reviewer." + task.reviewer_type))} · ${esc(cyc(task))}</p></div>
      <div class="head-r"><small class="muted" id="saved">${st.savedAt ? esc(t("v3.wiz.saved_at", { at: st.savedAt.replace("T", " ").slice(0, 16) })) : ""}</small></div></div>
    <ol class="wsteps">${S.map((s, i) => `<li class="${i === st.step ? "on" : i < st.step ? "done" : ""}"><button type="button" data-go="${i}">
      ${num[s] ? `<b>${num[s]}</b> ` : ""}${esc(t(label[s]))}</button></li>`).join("")}</ol>
    <form id="wf" novalidate>${body(cur, ctx)}
      ${Object.keys(st.errors).length ? `<p class="form-err" role="alert">${esc(t("form.missing", { n: Object.keys(st.errors).length }))}</p>` : ""}
      <div class="wnav">
        ${st.step > 0 ? `<button type="button" class="btn-ghost" id="back">← ${esc(t("v3.wiz.back"))}</button>` : "<span></span>"}
        <button type="button" class="btn-ghost" id="draft">${esc(t(st.saving ? "v3.wiz.saving" : "v3.wiz.save_draft"))}</button>
        ${cur === "review" ? `<button type="submit" class="btn btn-lg" id="submit">${esc(t("form.submit"))}</button>`
          : `<button type="button" class="btn" id="next">${esc(t("v3.wiz.next"))} →</button>`}
      </div></form>`;
  bind(main, ctx, cur);
}

function sectionsFor(layer) { return st.task.sections.filter((s) => s.layer === layer); }

function body(cur, ctx) {
  const { task } = st;
  const meta = ctx.meta;
  if (cur === "info") {
    const anon = meta.anonymous_groups.includes(task.reviewer_type);
    return `<section class="card"><h2>${esc(t("v3.wiz.info"))}</h2>
      <dl class="dl"><dt>${esc(t("common.employee_name"))}</dt><dd><b>${esc(task.employee_name)}</b> <small class="muted">${esc(task.employee_no)}</small></dd>
        <dt>${esc(t("common.position"))}</dt><dd>${esc(posLabel(task))}</dd>
        <dt>${esc(t("common.outlet"))}</dt><dd>${esc(task.outlet_name)} · ${esc(t("department." + task.department_code))}</dd>
        <dt>${esc(t("common.reviewer_type"))}</dt><dd>${esc(t("reviewer." + task.reviewer_type))}</dd>
        <dt>${esc(t("common.cycle"))}</dt><dd>${esc(cyc(task))} · ${esc(t("v3.task.due", { date: task.end_date }))}</dd></dl>
      ${task.reviewer_type !== "SELF" ? `<p class="anon-note ${anon ? "anon" : "named"}">${esc(t(anon ? "form.anon_yes" : "form.anon_no"))}</p>` : ""}
      ${task.reopen_reason ? `<p class="warn-text">${esc(t("v3.task.reopened", { reason: task.reopen_reason }))}</p>` : ""}
      <h3>${esc(t("v3.wiz.scale"))}</h3>${scaleGuide()}
      <p class="muted">${esc(t("v3.wiz.evidence_rule"))}</p>
      <p class="muted">${esc(t("v3.wiz.no_result"))}</p></section>`;
  }
  if (cur === "l1" || cur === "l2") {
    const secs = sectionsFor(cur === "l1" ? "1.0" : "2.0");
    const done = secs.reduce((n, s) => n + s.questions.filter((q) => st.answers[q]).length, 0);
    const total = secs.reduce((n, s) => n + s.questions.length, 0);
    return `<section class="card">
      <div class="layer-h${cur === "l2" ? " layer-2" : ""}"><span class="step step-h">${cur === "l1" ? "1.0" : "2.0"}</span>
        <div><b>${esc(t(cur === "l1" ? "layer.1" : "layer.2"))}</b><small>${esc(t(cur === "l1" ? "layer.1.note" : "layer.2.note"))}</small></div>
        <span class="progress" id="prog">${esc(t("form.progress", { done, total }))}</span></div>
      <p><button type="button" class="btn-link" id="help">${esc(t(st.help ? "v3.wiz.help_hide" : "v3.wiz.help_show"))}</button></p>
      ${st.help ? scaleGuide() : ""}
      ${secs.map((s, i) => `<fieldset class="sec sec-${s.code.toLowerCase()}">
        <legend class="sec-title">${cur === "l1" ? `1.${i + 1}` : "2.1"} ${esc(t("section." + s.code))}</legend>
        ${s.code === "COMMUNICATION" ? `<p class="muted sec-note">${esc(t("section.COMMUNICATION.note"))}</p>` : ""}
        ${cur === "l2" ? `<p class="cond">${esc(t("form.shown_role", { role: t("roleset." + task.role_set) }))}</p>` : ""}
        ${s.questions.map((q) => {
          const dim = (meta.culture_items || []).find((d) => d.items[0] === q);
          return (dim ? `<h4 class="dim-h">${esc(t("dim." + dim.code))} <small>${dim.items.join(", ")}</small></h4>` : "") + question(q, meta);
        }).join("")}</fieldset>`).join("")}</section>`;
  }
  if (cur === "l3") return growthStep(meta);
  // review
  const all = task.sections.flatMap((s) => s.questions);
  const missing = all.filter((q) => !st.answers[q]).length;
  const strength = (id, label) => `<div class="field${st.errors[id] ? " has-err" : ""}"><span>${esc(label)} *</span>
      ${compPicker(id, st[id], meta, !!st.errors[id])}</div>`;
  const text = (id, label) => `<label class="field" for="${id}"><span>${esc(label)} <small class="muted">(${esc(t("form.optional"))})</small></span>
      <textarea id="${id}" class="input" rows="2" maxlength="${meta.text_max}">${esc(st[id])}</textarea></label>`;
  const count = (c) => all.filter((q) => st.answers[q] === c).length;
  return `<section class="card"><h2>${esc(t("v3.wiz.review"))}</h2>
      <p>${esc(t("v3.wiz.review_count", { done: all.length - missing, total: all.length }))}
        ${missing ? `<span class="warn-text">${esc(t("v3.wiz.review_missing", { n: missing }))}</span>` : ""}</p>
      <ul class="rcount">${["5", "4", "3", "2", "1", "NO"].map((c) => `<li><b class="rb-key rb-${c}">${c === "NO" ? "N/O" : c}</b> ${count(c)}</li>`).join("")}</ul>
      <p class="muted small">${esc(t("v3.wiz.no_result"))}</p>
      <div class="fgrid fgrid-2 comp-grid">${strength("biggest_strength", t("form.biggest_strength"))}${strength("biggest_development", t("form.biggest_development"))}</div>
      ${text("outstanding_example", t("form.outstanding_example"))}${text("development_example", t("form.development_example"))}
      <p class="note">${esc(t("v3.wiz.final"))}</p></section>`;
}

function scaleGuide() {
  return `<ol class="how-scale">${["5", "4", "3", "2", "1", "NO"].map((c) => `<li><b class="rb-key rb-${c}">${c === "NO" ? "N/O" : c}</b>
    ${esc(t("rating." + c).replace(/^[^—]*—\s*/, ""))}</li>`).join("")}</ol>`;
}

function question(q, meta) {
  const a = st.answers[q];
  const btn = (c) => `<label class="rb rb-${c}${a === c ? " on" : ""}" title="${esc(t("rating." + c))}">
      <input type="radio" name="q_${q}" value="${c}" data-q="${q}"${a === c ? " checked" : ""}><span>${c === "NO" ? "N/O" : c}</span></label>`;
  const ev = st.evidence[q] || {};
  const evErr = st.errors["ev." + q];
  const evOpen = evErr || ev.type || (ev.note || "").trim() || (st.evOpen || {})[q];
  return `<div class="qrow${st.errors["q." + q] ? " has-err" : ""}" id="row_${q}">
    <span class="qlabel" id="ql_${q}"><span class="qc">${q}</span><span class="qtext">${has("qt." + q) ? `<b class="qt-title">${esc(t("qt." + q))}</b> ` : ""}${esc(t("q." + q))}${st.errors["q." + q] ? ` <small class="q-miss">${esc(t("v3.wiz.q_missing"))}</small>` : ""}</span></span>
    <div class="rate-btns" role="radiogroup" aria-labelledby="ql_${q}"><div class="rb-scale">${["1", "2", "3", "4", "5"].map(btn).join("")}</div>${btn("NO")}</div>
    <button type="button" class="ev-more${ev.type || (ev.note || "").trim() ? " has-ev" : ""}" data-more="${q}" aria-expanded="${evOpen ? "true" : "false"}"
      aria-controls="ev_${q}" title="${esc(t("v3.ev.title"))}">⋯</button>
    <small class="rmeaning" id="rm_${q}">${a ? esc(t("rating." + a).replace(/^[^—]*—\s*/, "")) : ""}</small>
    <div class="evidence${evErr ? " has-err" : ""}" id="ev_${q}"${evOpen ? "" : " hidden"}><b>${esc(t("v3.ev.title"))}</b>
      <select class="input" data-ev="${q}" data-k="type"${evErr ? ' aria-invalid="true"' : ""}>${options(meta.evidence_types, ev.type, (c) => t("v3.ev." + c))}</select>
      <input class="input" data-ev="${q}" data-k="note" maxlength="${meta.evidence_max}" value="${esc(ev.note || "")}" placeholder="${esc(t("v3.ev.note"))}">
    </div></div>`;
}

function growthStep(meta) {
  const G = meta.growth, g = st.growth;
  const err = (k) => st.errors["g." + k] ? ' aria-invalid="true"' : "";
  const sel = (key, list, val, label) => `<select class="input" data-g="${key}"${err(key)}>${options(list, val, label)}</select>`;
  // 3.0 Part 1 answers are buttons (like the 1–5 rating buttons), not dropdowns
  const btns = (key, list, val, label, colour, cls) => `<div class="rate-btns gbtns${cls ? " " + cls : ""}" role="radiogroup"${err(key)}>
    <div class="rb-scale">${list.map((c, i) => `<label class="rb ${colour(c, i)}${val === c ? " on" : ""}" title="${esc(label(c))}">
      <input type="radio" name="g_${key}" value="${c}" data-gb="${key}"${val === c ? " checked" : ""}><span>${esc(label(c))}</span></label>`).join("")}</div></div>`;
  const rbN = (_c, i) => "rb-" + (i + 1);
  const wealthRows = G.wealth.map((w) => {
    const row = g.wealth[w] || {};
    const ex = G.wealth_examples[w].map((x) => t("wex." + x)).join(" · ");
    return `<div class="wrow"><div class="wname"><b>${esc(t("wealth." + w))}</b><small>${esc(t("h.examples"))} ${esc(ex)}</small></div>
      <div class="wfields">
        <div class="gfield"><span>${esc(t("h.satisfaction"))}</span>${btns(w + ".satisfaction", G.satisfaction, row.satisfaction, (c) => c, rbN)}
          <small class="rmeaning">${row.satisfaction ? esc(t("sat." + row.satisfaction).replace(/^\d\s*=\s*/, "")) : ""}</small></div>
        <div class="gfield"><span>${esc(t("h.progress"))}</span>${btns(w + ".progress", G.progress, row.progress, (c) => t("prog." + c), rbN, "gb-text")}</div>
        <div class="gfield"><span>${esc(t("h.priority"))}</span>${btns(w + ".priority", G.priority, row.priority, (c) => t("prio." + c), () => "rb-p", "gb-text gb-3")}</div>
      </div></div>`;
  }).join("");
  const field = (key, label, list, lab) => `<label class="field${st.errors["g." + key] ? " has-err" : ""}"><span>${esc(label)}</span>${sel(key, list, g[key], lab)}</label>`;
  return `<section class="card growth-card">
    <div class="layer-h"><span class="step step-h">3.0</span><div><b>${esc(t("h.section").replace(/^3\.0\s*/, ""))}</b>
      <small>${esc(t("v3.happy.confidential"))}</small></div></div>
    <p class="hnote">${esc(t("h.section.note"))}</p>
    <h3>${esc(t("h.part1"))}</h3><div class="wealth">${wealthRows}</div>
    <h3>${esc(t("h.part2"))}</h3>
    <div class="fgrid">${field("core_skill", t("h.core_skill"), G.core_skills, (c) => t("skill." + c))}
      ${field("current_level", t("h.current_level"), G.levels, (c) => t("glevel." + c))}
      ${field("target_level", t("h.target_level"), G.levels, (c) => t("glevel." + c))}</div>
    <fieldset class="skills${st.errors["g.skills"] ? " has-err" : ""}"><legend>${esc(t("h.skills"))} <small id="skn">${esc(t("h.skills_count", { n: g.skills.length }))}</small></legend>
      ${G.dev_skills.map((c) => `<label class="chk"><input type="checkbox" value="${c}"${g.skills.includes(c) ? " checked" : ""}${!g.skills.includes(c) && g.skills.length >= G.dev_skills_max ? " disabled" : ""}> ${esc(t("skill." + c))}</label>`).join("")}
    </fieldset>
    <h3>${esc(t("h.part3"))}</h3>
    <div class="fgrid fgrid-2">${field("priority_wealth", t("h.priority_wealth"), G.wealth, (c) => t("wealth." + c))}
      ${field("priority_skill", t("h.priority_skill"), G.priority_skills, (c) => t("skill." + c))}</div></section>`;
}

// ---------------------------------------------------------------- validation per step (server re-checks everything)
function check(cur, meta) {
  const e = {};
  const secs = cur === "l1" ? sectionsFor("1.0") : cur === "l2" ? sectionsFor("2.0") : cur === "review" ? st.task.sections : [];
  for (const s of secs) for (const q of s.questions) {
    if (!st.answers[q]) e["q." + q] = "required";
  }
  if ((cur === "l3" || cur === "review") && st.task.growth) {
    const g = st.growth;
    for (const w of meta.growth.wealth) for (const k of ["satisfaction", "progress", "priority"]) if (!(g.wealth[w] || {})[k]) e[`g.${w}.${k}`] = "required";
    for (const k of ["core_skill", "current_level", "target_level", "priority_wealth", "priority_skill"]) if (!g[k]) e["g." + k] = "required";
  }
  if (cur === "review") for (const f of ["biggest_strength", "biggest_development"]) if (!st[f]) e[f] = "required";
  return e;
}

function payload() {
  const codes = new Set(st.task.sections.flatMap((s) => s.questions));
  const answers = Object.fromEntries(Object.entries(st.answers).filter(([q]) => codes.has(q)));
  const evidence = Object.fromEntries(Object.entries(st.evidence)
    .filter(([q, v]) => answers[q] && v && (v.type || (v.note || "").trim())));
  const p = { answers, evidence, biggest_strength: st.biggest_strength, biggest_development: st.biggest_development,
    outstanding_example: st.outstanding_example, development_example: st.development_example };
  if (st.task.growth) p.growth = st.growth;
  return p;
}

async function saveDraft(main, quiet) {
  st.saving = true;
  try {
    const r = await put(`/api/my/tasks/${st.task.id}/draft`, payload());
    st.savedAt = r.saved_at;
    const el = main.querySelector("#saved");
    if (el) el.textContent = t("v3.wiz.saved_at", { at: r.saved_at.replace("T", " ").slice(0, 16) });
    if (!quiet) toast(t("v3.wiz.saved"));
  } catch (e) { if (!quiet) toast(errMsg(e), "err"); }
  st.saving = false;
}

function focusFirstError(main) {
  const first = main.querySelector('.has-err, [aria-invalid="true"]');
  if (first) first.scrollIntoView({ behavior: "smooth", block: "center" });
}

function bind(main, ctx, cur) {
  const meta = ctx.meta;
  const f = main.querySelector("#wf");
  const go = async (i) => { saveDraft(main, true); st.step = i; st.errors = {}; draw(main, ctx); window.scrollTo(0, 0); };
  main.querySelectorAll("[data-go]").forEach((b) => b.onclick = () => {
    const i = Number(b.dataset.go);
    if (i <= st.step) return go(i);
    // moving forward: every step in between must be complete
    const S = steps();
    for (let k = st.step; k < i; k++) {
      const e = check(S[k], meta);
      if (Object.keys(e).length) { st.step = k; st.errors = e; draw(main, ctx); focusFirstError(main); return; }
    }
    go(i);
  });
  const back = main.querySelector("#back");
  if (back) back.onclick = () => go(st.step - 1);
  main.querySelector("#draft").onclick = () => saveDraft(main, false);
  const next = main.querySelector("#next");
  if (next) next.onclick = () => {
    st.errors = check(cur, meta);
    if (Object.keys(st.errors).length) { draw(main, ctx); focusFirstError(main); return; }
    go(st.step + 1);
  };
  const help = main.querySelector("#help");
  if (help) help.onclick = () => { st.help = !st.help; draw(main, ctx); };
  f.querySelectorAll(".rate-btns input[data-q]").forEach((r) => r.addEventListener("change", () => {
    const q = r.dataset.q;
    st.answers[q] = r.value;
    delete st.errors["q." + q];
    const row = r.closest(".qrow");
    row.classList.remove("has-err");
    const miss = row.querySelector(".q-miss");
    if (miss) miss.remove();
    row.querySelectorAll(".rb").forEach((l) => l.classList.toggle("on", l.contains(r)));
    row.querySelector(".rmeaning").textContent = t("rating." + r.value).replace(/^[^—]*—\s*/, "");
    const prog = main.querySelector("#prog");
    if (prog) {
      const secs = sectionsFor(cur === "l1" ? "1.0" : "2.0");
      prog.textContent = t("form.progress", { done: secs.reduce((n, s) => n + s.questions.filter((x) => st.answers[x]).length, 0),
        total: secs.reduce((n, s) => n + s.questions.length, 0) });
    }
  }));
  f.querySelectorAll("[data-more]").forEach((b) => b.addEventListener("click", () => {
    const q = b.dataset.more, box = f.querySelector("#ev_" + q);
    const open = box.hidden;
    box.hidden = !open;
    b.setAttribute("aria-expanded", open ? "true" : "false");
    st.evOpen = Object.assign({}, st.evOpen, { [q]: open });
    if (open) box.querySelector("select").focus();
  }));
  f.querySelectorAll("[data-ev]").forEach((el) => el.addEventListener(el.tagName === "SELECT" ? "change" : "input", () => {
    const q = el.dataset.ev;
    st.evidence[q] = Object.assign({}, st.evidence[q], { [el.dataset.k]: el.value.slice(0, meta.evidence_max) });
    delete st.errors["ev." + q];
  }));
  f.querySelectorAll("input[data-gb]").forEach((el) => el.addEventListener("change", () => {
    const [a, b] = el.dataset.gb.split(".");
    st.growth.wealth[a] = Object.assign({}, st.growth.wealth[a], { [b]: el.value });
    delete st.errors["g." + el.dataset.gb];
    const grp = el.closest(".gbtns");
    grp.removeAttribute("aria-invalid");
    grp.querySelectorAll(".rb").forEach((l) => l.classList.toggle("on", l.contains(el)));
    const m = el.closest(".gfield").querySelector(".rmeaning");
    if (m) m.textContent = t("sat." + el.value).replace(/^\d\s*=\s*/, "");
  }));
  f.querySelectorAll("select[data-g]").forEach((el) => el.addEventListener("change", () => {
    const [a, b] = el.dataset.g.split(".");
    if (b) st.growth.wealth[a] = Object.assign({}, st.growth.wealth[a], { [b]: el.value }); else st.growth[a] = el.value;
    delete st.errors["g." + el.dataset.g];
    el.removeAttribute("aria-invalid");
  }));
  const box = f.querySelector(".skills");
  if (box) box.addEventListener("change", () => {
    st.growth.skills = [...box.querySelectorAll("input:checked")].map((i) => i.value);
    const full = st.growth.skills.length >= meta.growth.dev_skills_max;
    box.querySelectorAll("input").forEach((i) => { i.disabled = !i.checked && full; });
    box.querySelector("#skn").textContent = t("h.skills_count", { n: st.growth.skills.length });
  });
  for (const id of ["biggest_strength", "biggest_development"]) {
    wireCompPicker(f, id, meta, (v) => { st[id] = v; delete st.errors[id]; });
  }
  for (const id of ["outstanding_example", "development_example"]) {
    const el = f.querySelector("#" + id);
    if (el) el.addEventListener("input", () => { st[id] = el.value.slice(0, meta.text_max); });
  }
  f.onsubmit = async (e) => {
    e.preventDefault();
    const S = steps();
    for (let k = 0; k < S.length; k++) {
      const errs = check(S[k], meta);
      if (Object.keys(errs).length) { st.step = k; st.errors = errs; draw(main, ctx); focusFirstError(main); return; }
    }
    if (!confirm(t("v3.wiz.confirm"))) return;
    const btn = main.querySelector("#submit");
    btn.disabled = true;
    try {
      const { id } = await post(`/api/my/tasks/${st.task.id}/submit`, payload());
      st = null;
      toast(t("form.success"));
      location.hash = "#/assessment/" + id;
    } catch (x) {
      btn.disabled = false;
      if (x.body && x.body.errors) {
        st.errors = x.body.errors;
        const S2 = steps();
        const bad = Object.keys(st.errors)[0] || "";
        const q = bad.replace(/^(q|ev)\./, "");
        const k = S2.findIndex((s) => (s === "l1" && sectionsFor("1.0").some((x) => x.questions.includes(q)))
          || (s === "l2" && sectionsFor("2.0").some((x) => x.questions.includes(q))) || (s === "l3" && bad.startsWith("growth")));
        if (k >= 0) st.step = k;
        draw(main, ctx);
      }
      toast(errMsg(x), "err");
    }
  };
}
