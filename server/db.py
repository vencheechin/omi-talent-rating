"""Database connection, schema setup and reference-data loading."""
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone

import questionnaire as qn

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
I18N_DIR = os.path.join(ROOT, "i18n")
LANGS = ["en", "zh-Hans"]   # Traditional Chinese removed at HQ request (i18n/zh-Hant.json kept, unused)


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect(path):
    con = sqlite3.connect(path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    if sys.platform != "emscripten":          # the in-browser build has no shared memory for WAL
        con.execute("PRAGMA journal_mode = WAL")
    return con


# Safe migrations: columns added after the first release. Existing databases get them on start-up;
# nothing is dropped or rewritten, so assessment history is preserved.
MIGRATIONS = [
    ("users", "is_admin", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "perm_level", "TEXT NOT NULL DEFAULT 'EMPLOYEE'"),
    ("users", "password_hash", "TEXT"),
    ("users", "must_change_password", "INTEGER NOT NULL DEFAULT 0"),
    ("review_cycles", "results_released", "INTEGER NOT NULL DEFAULT 0"),
    ("review_cycles", "closed_at", "TEXT"),
    ("reviewers", "assigned_by", "INTEGER"),
    ("reviewers", "assigned_at", "TEXT"),
    ("reviewers", "reminded_at", "TEXT"),
    ("assessments", "questionnaire_version", "TEXT NOT NULL DEFAULT '2026.1'"),
    ("assessments", "reopened_count", "INTEGER NOT NULL DEFAULT 0"),
    ("assessments", "updated_at", "TEXT"),
    ("responses", "evidence_type", "TEXT"),
    ("responses", "evidence_note", "TEXT"),
    ("assessments", "superseded_by", "INTEGER"),
    ("reviewers", "reopen_reason", "TEXT"),
    ("reviewers", "reopened_by", "INTEGER"),
    ("reviewers", "reopened_at", "TEXT"),
    ("development_plans", "approval", "TEXT NOT NULL DEFAULT 'PROPOSED'"),
    ("talent_scores", "a8", "REAL"),
    # V3.1
    ("talent_scores", "master_many", "REAL"),
    ("talent_scores", "value_creation", "REAL"),
    ("assessments", "value_outcome", "TEXT"),
    ("assessments", "value_evidence", "TEXT"),
    # V3.2 evidence classifications (Behaviour -> Results -> Sustainable Impact)
    ("responses", "evidence_level", "TEXT"),
    ("responses", "evidence_action", "TEXT"),
    ("responses", "evidence_outcome", "TEXT"),
]
# Tables whose CHECK rules / NOT NULLs changed: rebuilt from schema.sql when a marker column is missing.
# Rows are copied column by column, so history is kept.
REBUILDS = [("development_plans", "contribution_area"), ("wealth_responses", "target"),
            ("growth_profiles", "core_progress"), ("growth_skills", "current_level")]


def _rebuild(con, table):
    import re
    with open(os.path.join(HERE, "schema.sql"), encoding="utf-8") as f:
        ddl = re.search(r"CREATE TABLE IF NOT EXISTS %s \(.*?\n\);" % table, f.read(), re.S).group(0)
    old = [r[1] for r in con.execute("PRAGMA table_info(%s)" % table)]
    con.commit()
    con.execute("PRAGMA foreign_keys = OFF")
    con.execute(ddl.replace("IF NOT EXISTS %s" % table, "%s__new" % table))
    new = [r[1] for r in con.execute("PRAGMA table_info(%s__new)" % table)]
    cols = ", ".join(c for c in old if c in new)
    con.execute("INSERT INTO %s__new (%s) SELECT %s FROM %s" % (table, cols, cols, table))
    con.execute("DROP TABLE %s" % table)
    con.execute("ALTER TABLE %s__new RENAME TO %s" % (table, table))
    con.commit()
    con.execute("PRAGMA foreign_keys = ON")


def migrate(con):
    added = []
    for table, marker in REBUILDS:
        have = {r[1] for r in con.execute("PRAGMA table_info(%s)" % table)}
        if have and marker not in have:
            _rebuild(con, table)
            added.append((table, marker))
    for table, col, ddl in MIGRATIONS:
        have = {r[1] for r in con.execute("PRAGMA table_info(%s)" % table)}
        if have and col not in have:
            con.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, col, ddl))
            added.append((table, col))
    if ("users", "perm_level") in added:   # first upgrade: suggest a level from the organisation role
        import perms
        for role, level in perms.FROM_ROLE.items():
            con.execute("UPDATE users SET perm_level = ? WHERE role = ?", (level, role))
    con.execute("INSERT OR IGNORE INTO questionnaire_versions(version, status, note) VALUES ('2026.1', 'ACTIVE', "
                "'1.0 universal (21) + 2.0 role sets + 3.0 growth (current approved set)')")
    # V3.0 26-question set (+ 1.4), then V3.1 28-question set: each the next questionnaire version, once
    for note in qn.VERSION_NOTES:
        _next_version(con, note)
    return added


def _next_version(con, note):
    if not con.execute("SELECT 1 FROM questionnaire_versions WHERE note = ?", (note,)).fetchone():
        cur = current_version(con)
        major, _, minor = cur.partition(".")
        ver = "%s.%d" % (major, int(minor or 0) + 1)
        while con.execute("SELECT 1 FROM questionnaire_versions WHERE version = ?", (ver,)).fetchone():
            ver = "%s.%d" % (major, int(ver.split(".")[1]) + 1)
        con.execute("UPDATE questionnaire_versions SET status = 'RETIRED' WHERE status = 'ACTIVE'")
        con.execute("INSERT INTO questionnaire_versions(version, status, approved_at, note) VALUES (?, 'ACTIVE', ?, ?)",
                    (ver, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), note))


def init_schema(con):
    with open(os.path.join(HERE, "schema.sql"), encoding="utf-8") as f:
        con.executescript(f.read())
    migrate(con)
    with open(os.path.join(HERE, "views.sql"), encoding="utf-8") as f:
        con.executescript(f.read())
    load_reference_data(con)
    load_translations(con)
    con.commit()


def load_reference_data(con):
    for code, seq, rule in qn.SECTIONS:
        con.execute("INSERT OR REPLACE INTO question_sections(code, seq, condition_rule) VALUES (?,?,?)",
                    (code, seq, rule))
        for i, q in enumerate(qn.QUESTIONS[code], 1):
            con.execute("INSERT OR REPLACE INTO questions(code, section_code, seq, active) VALUES (?,?,?,1)",
                        (q, code, i))
    # Archived codes stay in the table (inactive) so old responses keep a valid question code
    live = set(qn.ALL_QUESTIONS)
    for ver, secs in qn.ARCHIVE.items():
        for code, qs in secs.items():
            for i, q in enumerate(qs, 1):
                if q not in live:
                    con.execute("INSERT OR REPLACE INTO questions(code, section_code, seq, active) VALUES (?,?,?,0)",
                                (q, code, 100 + i))
    for i, (code, value) in enumerate(qn.RATING_SCALE, 1):
        con.execute("INSERT OR REPLACE INTO rating_scale(code, value, seq) VALUES (?,?,?)", (code, value, i))
    for code in qn.REVIEWER_TYPES:
        con.execute("INSERT OR IGNORE INTO reviewer_types(code) VALUES (?)", (code,))
    for i, code in enumerate(qn.STRENGTH_OPTIONS + qn.ARCHIVED_STRENGTH_OPTIONS, 1):
        con.execute("INSERT OR REPLACE INTO strength_options(code, seq) VALUES (?,?)", (code, i))
    for code, rank, oic, am in qn.POSITIONS:
        con.execute("INSERT OR REPLACE INTO positions(code, rank, is_oic_or_above, is_area_manager) VALUES (?,?,?,?)",
                    (code, rank, oic, am))


def load_translations(con):
    """i18n/*.json are the editable source; the translations table is what the API serves
    (so a future admin screen can edit wording in the database)."""
    con.execute("DELETE FROM translations")
    for lang in LANGS:
        with open(os.path.join(I18N_DIR, lang + ".json"), encoding="utf-8") as f:
            data = json.load(f)
        con.executemany("INSERT INTO translations(lang, key, value) VALUES (?,?,?)",
                        [(lang, k, v) for k, v in data.items()])
    # Question wording approved in the Admin Portal (question_changes) overrides the files, in order
    for r in con.execute("""SELECT lang, question_code, new_text FROM question_changes WHERE status = 'APPROVED'
                            ORDER BY decided_at, id""").fetchall():
        con.execute("INSERT OR REPLACE INTO translations(lang, key, value) VALUES (?,?,?)",
                    (r[0], "q." + r[1], r[2]))


def current_version(con):
    r = con.execute("SELECT version FROM questionnaire_versions WHERE status = 'ACTIVE' "
                    "ORDER BY approved_at DESC, version DESC LIMIT 1").fetchone()
    return r[0] if r else qn.VERSION


def rows(con, sql, params=()):
    return [dict(r) for r in con.execute(sql, params).fetchall()]


def one(con, sql, params=()):
    r = con.execute(sql, params).fetchone()
    return dict(r) if r else None
