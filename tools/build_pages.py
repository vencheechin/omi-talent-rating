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

with open(db, "rb") as f:
    digest = hashlib.sha256(f.read() + json.dumps(bundle, sort_keys=True).encode()).hexdigest()[:12]
with open(os.path.join(OUT, "bundle.json"), "w", encoding="utf-8") as f:
    json.dump({"version": digest, "files": bundle}, f, ensure_ascii=False)
shutil.copy(os.path.join(ROOT, "tools", "backend.js"), os.path.join(OUT, "backend.js"))

idx = os.path.join(OUT, "index.html")
with open(idx, encoding="utf-8") as f:
    html = f.read()
html = html.replace('<script type="module"', '<script src="backend.js"></script>\n  <script type="module"', 1)
html = html.replace('<p class="boot">OMI</p>', '<p class="boot">OMI<small>Loading… 加载中…</small></p>', 1)
with open(idx, "w", encoding="utf-8") as f:
    f.write(html)
open(os.path.join(OUT, ".nojekyll"), "w").close()
print("built docs/ version", digest, "db", os.path.getsize(db) // 1024, "KB")
