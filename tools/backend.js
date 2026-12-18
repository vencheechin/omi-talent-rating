// GitHub Pages build: runs the OMI Python API (server/*.py) inside the browser with Pyodide.
// Each visitor has their own demo database, saved in this browser (IndexedDB).
// Add ?reset to the address to start again from the original demo data.
(function () {
  const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.2/full/";
  const DB_PATH = "/omi/data/omi.db";
  let ready = null, py = null, handle = null, version = null, saveTimer = null;
  // Response cache. The database lives in this browser and changes only through this browser's own writes,
  // so a GET answer stays exact until the next write. Pages are answered from here at once (even while
  // Python is still starting); any write clears it. Keyed by build version, cleared by ?reset.
  let cache = {}, cacheTimer = null, bundleP = null;
  const KEEP_ON_WRITE = /^\/api\/(login|logout|assessments\/preview)$/;

  const idb = () => new Promise((res, rej) => {
    const r = indexedDB.open("omi-talent", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("files");
    r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error);
  });
  async function idbGet(key) {
    const d = await idb();
    return new Promise((res) => { const q = d.transaction("files").objectStore("files").get(key); q.onsuccess = () => res(q.result); q.onerror = () => res(null); });
  }
  async function idbPut(key, val) {
    const d = await idb();
    return new Promise((res) => { const tx = d.transaction("files", "readwrite"); tx.objectStore("files").put(val, key); tx.oncomplete = res; tx.onerror = res; });
  }
  function loadScript(src) {
    return new Promise((res, rej) => { const s = document.createElement("script"); s.src = src; s.onload = res; s.onerror = rej; document.head.appendChild(s); });
  }

  function saveCache() {
    clearTimeout(cacheTimer);
    cacheTimer = setTimeout(() => idbPut("cache", { version, entries: cache }), 400);
  }

  // Phase 1 (fast): build version + cached answers + answers prebuilt at build time (sign-in list, texts)
  const early = (async () => {
    bundleP = fetch("bundle.json", { cache: "no-store" }).then((r) => r.json());
    const [bundle, saved] = await Promise.all([bundleP, idbGet("cache").catch(() => null)]);
    version = bundle.version;
    if (location.search.includes("reset")) return;
    cache = Object.assign({}, bundle.prebuilt || {}, saved && saved.version === version ? saved.entries : {});
  })();

  async function boot() {
    const [_, bundle] = await Promise.all([loadScript(PYODIDE + "pyodide.js"), bundleP || fetch("bundle.json", { cache: "no-store" }).then((r) => r.json())]);
    version = bundle.version;
    py = await loadPyodide({ indexURL: PYODIDE });
    await py.loadPackage("sqlite3");
    const FS = py.FS;
    for (const dir of ["/omi", "/omi/server", "/omi/i18n", "/omi/org", "/omi/data"]) { try { FS.mkdir(dir); } catch (e) { /* exists */ } }
    for (const [path, text] of Object.entries(bundle.files)) FS.writeFile("/omi/" + path, text);

    if (location.search.includes("reset")) {
      await idbPut("db", null); await idbPut("cache", null); cache = {};
      history.replaceState(null, "", location.pathname + location.hash);
    }
    const saved = await idbGet("db");
    let bytes = saved && saved.version === version ? saved.bytes : null;
    if (!bytes) bytes = new Uint8Array(await (await fetch("omi.db?v=" + version)).arrayBuffer());
    FS.writeFile(DB_PATH, bytes);

    py.runPython(`
import sys, json
sys.path.insert(0, "/omi/server")
import app
app.DEMO = True   # public demo: password-free account picker
app.open_db("${DB_PATH}")
def handle(method, path, auth, body):
    status, payload = app.dispatch(method, path, auth, body.encode("utf-8"))
    return json.dumps([status, payload], ensure_ascii=False)
`);
    handle = py.globals.get("handle");
  }

  function scheduleSave() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => idbPut("db", { version, bytes: py.FS.readFile(DB_PATH) }), 300);
  }

  ready = boot();   // start Python straight away, in the background

  // Once Python is up, answer the pages a signed-in person usually opens, in small steps between
  // frames, so moving between them is instant too. Paths match exactly what the pages ask for.
  const warmed = new Set();
  function run(method, path, auth) {
    const key = (auth || "") + " " + path;
    if (key in cache) return cache[key];
    const [status, data] = JSON.parse(handle(method, path, auth || "", ""));
    if (status === 200) cache[key] = data;
    return status === 200 ? data : null;
  }
  async function warm(auth) {
    if (!auth || warmed.has(auth)) return;
    warmed.add(auth);
    await ready;
    const me = run("GET", "/api/me", auth), meta = run("GET", "/api/meta", auth);
    if (!me || !meta) return;
    const caps = me.caps || [];
    const orgWide = caps.includes("VIEW_ORG");
    const c = meta.latest_cycle_id, e = me.employee_id, q = "cycle_id=" + c;
    const rq = "cycle_id=" + (orgWide ? c : meta.latest_released_cycle_id);
    const paths = ["/api/my/summary", "/api/my/tasks", "/api/my/history", "/api/org/chart", "/api/employees/" + e,
      "/api/assessments?employee_id=" + e, "/api/employees/" + e + "/360"];
    if (me.has_team) paths.push("/api/my/team");
    if (me.is_admin) {
      paths.unshift("/api/admin/overview?" + q, "/api/admin/ninebox?" + q, "/api/admin/cycles", "/api/settings");
    }
    if (caps.includes("HAPPINESS_AGGREGATE")) {
      paths.push("/api/happiness/heatmap?" + q + "&by=department", "/api/happiness/trend?grain=Q", "/api/happiness/interests?" + q,
        "/api/happiness/mastery?" + q);
    }
    if (me.can_view_dashboards) {
      paths.push(...["distribution", "culture", "pipeline", "risk"].map((d) => "/api/dashboard/" + d + "?" + rq + "&by=outlet"),
        "/api/dashboard/trend?grain=Q", "/api/dashboard/contribution?" + rq, "/api/employees");
    }
    for (const p of paths) {
      await new Promise((r) => setTimeout(r, 0));
      try { run("GET", p, auth); } catch (err) { /* best effort */ }
    }
    saveCache();
  }

  window.OMI_BACKEND = async function (method, path, auth, body) {
    const key = (auth || "") + " " + path;
    if (auth) warm(auth);
    if (method === "GET") {
      await early;
      if (key in cache || path in cache) return { ok: true, status: 200, data: key in cache ? cache[key] : cache[path] };
    }
    await ready;
    const [status, data] = JSON.parse(handle(method, path, auth || "", body || ""));
    if (method === "GET" && status === 200) { cache[key] = data; saveCache(); }
    if (method !== "GET" && status < 400) {
      scheduleSave();
      if (!KEEP_ON_WRITE.test(path)) { cache = {}; warmed.clear(); saveCache(); warm(auth); }
    }
    return { ok: status >= 200 && status < 300, status, data };
  };
})();
