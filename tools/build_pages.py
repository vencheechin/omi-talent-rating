"""Build the static GitHub Pages site into docs/.

The same Python API (server/*.py) runs in the visitor's browser with Pyodide, on a
pre-seeded SQLite demo database. Each visitor gets their own copy, saved in the browser.

    python3 tools/build_pages.py
"""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs")

sys.path.insert(0, os.path.join(ROOT, "server"))
import orgchart  # noqa: E402

# Ship the latest master org chart (from the OMI Org Chart system) with the site.
print({None: "Org chart: master not found, shipping the existing copy",
       False: "Org chart: copy matches the master",
       True: "Org chart: copy refreshed from the master"}[orgchart.sync_copy()])

shutil.rmtree(OUT, ignore_errors=True)
shutil.copytree(os.path.join(ROOT, "web"), OUT)

bundle = {}
for d, exts in (("server", (".py", ".sql")), ("i18n", (".json",)), ("org", (".json",))):
    for name in sorted(os.listdir(os.path.join(ROOT, d))):
        if name.endswith(exts):
            with open(os.path.join(ROOT, d, name), encoding="utf-8") as f:
                bundle[f"{d}/{name}"] = f.read()

db = os.path.join(OUT, "omi.db")
code = ("import sys; sys.path.insert(0, %r); import app; app.open_db(%r, True); "
        "app.CON.execute('PRAGMA journal_mode = DELETE'); app.CON.commit(); app.CON.close()") % (os.path.join(ROOT, "server"), db)
subprocess.run([sys.executable, "-I", "-c", code], check=True)
con = sqlite3.connect(db); con.execute("VACUUM"); con.close()
for ext in ("-shm", "-wal"):
    if os.path.exists(db + ext):
        os.remove(db + ext)

h = hashlib.sha256()
with open(db, "rb") as f:
    h.update(f.read())
h.update(json.dumps(bundle, sort_keys=True).encode())
for d, _dirs, files in sorted(os.walk(os.path.join(ROOT, "web"))):
    for name in sorted(files):
        with open(os.path.join(d, name), "rb") as f:
            h.update(f.read())
with open(os.path.join(ROOT, "tools", "backend.js"), "rb") as f:
    h.update(f.read())
digest = h.hexdigest()[:12]

# Cache busting: GitHub Pages lets browsers cache files for 10 minutes, so every script and stylesheet
# URL carries the build version. A new build is then always loaded as a whole (no old/new mix).
import re
for d, _dirs, files in os.walk(os.path.join(OUT, "js")):
    for name in files:
        if name.endswith(".js"):
            p = os.path.join(d, name)
            with open(p, encoding="utf-8") as f:
                src = f.read()
            src = re.sub(r'(from\s+"\.{1,2}/[^"?]+\.js)"', r'\1?v=%s"' % digest, src)
            with open(p, "w", encoding="utf-8") as f:
                f.write(src)
# Answers that need no sign-in, computed now so the first page appears before Python has started
code = ("import sys, json; sys.path.insert(0, %r); import app; app.open_db(%r); out = {}\n"
        "app.DEMO = True\n"
        "for p in ['/api/auth-mode', '/api/demo-users', '/api/i18n/en', '/api/i18n/zh-Hans']:\n"
        "    s, d = app.dispatch('GET', p, None, b''); assert s == 200, p; out[p] = d\n"
        "print(json.dumps(out, ensure_ascii=False))") % (os.path.join(ROOT, "server"), db + ".tmp")
shutil.copy(db, db + ".tmp")   # work on a copy: the shipped database stays byte-identical
prebuilt = json.loads(subprocess.run([sys.executable, "-I", "-c", code], check=True, capture_output=True, text=True).stdout)
for ext in ("", "-shm", "-wal"):
    if os.path.exists(db + ".tmp" + ext):
        os.remove(db + ".tmp" + ext)
with open(os.path.join(OUT, "bundle.json"), "w", encoding="utf-8") as f:
    json.dump({"version": digest, "files": bundle, "prebuilt": prebuilt}, f, ensure_ascii=False)
shutil.copy(os.path.join(ROOT, "tools", "backend.js"), os.path.join(OUT, "backend.js"))

idx = os.path.join(OUT, "index.html")
with open(idx, encoding="utf-8") as f:
    html = f.read()
html = html.replace('<script type="module"', '<script src="backend.js?v=%s"></script>\n  <script type="module"' % digest, 1)
html = html.replace('href="css/app.css"', 'href="css/app.css?v=%s"' % digest, 1)
html = html.replace('src="js/app.js"', 'src="js/app.js?v=%s"' % digest, 1)
html = html.replace('<p class="boot">OMI</p>', '<p class="boot">OMI<small>Loading… 加载中…</small></p>', 1)
with open(idx, "w", encoding="utf-8") as f:
    f.write(html)
open(os.path.join(OUT, ".nojekyll"), "w").close()
print("built docs/ version", digest, "db", os.path.getsize(db) // 1024, "KB")
