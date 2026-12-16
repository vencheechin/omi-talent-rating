// GitHub Pages build: runs the OMI Python API (server/*.py) inside the browser with Pyodide.
// Each visitor has their own demo database, saved in this browser (IndexedDB).
// Add ?reset to the address to start again from the original demo data.
(function () {
  const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.2/full/";
  const DB_PATH = "/omi/data/omi.db";
  let ready = null, py = null, handle = null, version = null, saveTimer = null;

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

  async function boot() {
    const [_, bundle] = await Promise.all([loadScript(PYODIDE + "pyodide.js"), fetch("bundle.json", { cache: "no-store" }).then((r) => r.json())]);
    version = bundle.version;
    py = await loadPyodide({ indexURL: PYODIDE });
    await py.loadPackage("sqlite3");
    const FS = py.FS;
    for (const dir of ["/omi", "/omi/server", "/omi/i18n", "/omi/org", "/omi/data"]) { try { FS.mkdir(dir); } catch (e) { /* exists */ } }
    for (const [path, text] of Object.entries(bundle.files)) FS.writeFile("/omi/" + path, text);

    if (location.search.includes("reset")) { await idbPut("db", null); history.replaceState(null, "", location.pathname + location.hash); }
    const saved = await idbGet("db");
    let bytes = saved && saved.version === version ? saved.bytes : null;
    if (!bytes) bytes = new Uint8Array(await (await fetch("omi.db?v=" + version)).arrayBuffer());
    FS.writeFile(DB_PATH, bytes);

    py.runPython(`
import sys, json
sys.path.insert(0, "/omi/server")
import app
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

  window.OMI_BACKEND = async function (method, path, auth, body) {
    if (!ready) ready = boot();
    await ready;
    const [status, data] = JSON.parse(handle(method, path, auth || "", body || ""));
    if (method !== "GET" && status < 400) scheduleSave();
    return { ok: status >= 200 && status < 300, status, data };
  };
})();
