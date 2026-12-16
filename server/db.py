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


def init_schema(con):
    with open(os.path.join(HERE, "schema.sql"), encoding="utf-8") as f:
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
    for i, (code, value) in enumerate(qn.RATING_SCALE, 1):
        con.execute("INSERT OR REPLACE INTO rating_scale(code, value, seq) VALUES (?,?,?)", (code, value, i))
    for code in qn.REVIEWER_TYPES:
        con.execute("INSERT OR IGNORE INTO reviewer_types(code) VALUES (?)", (code,))
    for i, code in enumerate(qn.STRENGTH_OPTIONS, 1):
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


def rows(con, sql, params=()):
    return [dict(r) for r in con.execute(sql, params).fetchall()]


def one(con, sql, params=()):
    r = con.execute(sql, params).fetchone()
    return dict(r) if r else None
