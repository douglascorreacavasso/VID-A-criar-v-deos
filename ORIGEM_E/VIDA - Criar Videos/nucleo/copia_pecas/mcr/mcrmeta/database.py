from __future__ import annotations
import sqlite3, json, hashlib
from pathlib import Path
from typing import Any

SCHEMA = '''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS sources (
 id INTEGER PRIMARY KEY, path TEXT NOT NULL UNIQUE, sha256 TEXT NOT NULL,
 size_bytes INTEGER NOT NULL, mtime_ns INTEGER NOT NULL,
 fmt TEXT NOT NULL, status TEXT NOT NULL, note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS datasets (
 id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
 group_name TEXT NOT NULL, row_count INTEGER NOT NULL DEFAULT 0,
 time_column TEXT, id_column TEXT, UNIQUE(source_id,group_name)
);
CREATE TABLE IF NOT EXISTS series (
 id INTEGER PRIMARY KEY, dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
 field TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0,
 UNIQUE(dataset_id,field)
);
CREATE TABLE IF NOT EXISTS points (
 series_id INTEGER NOT NULL REFERENCES series(id) ON DELETE CASCADE,
 row_index INTEGER NOT NULL, time_key TEXT, entity_key TEXT, value REAL NOT NULL,
 locator TEXT NOT NULL, PRIMARY KEY(series_id,row_index)
);
CREATE INDEX IF NOT EXISTS idx_pts_time ON points(time_key);
CREATE TABLE IF NOT EXISTS formulas (
 id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
 sheet TEXT NOT NULL, cell TEXT NOT NULL, expression TEXT NOT NULL,
 cached_value TEXT, references_json TEXT NOT NULL, normalized TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_formula_norm ON formulas(normalized);
CREATE TABLE IF NOT EXISTS relations (
 id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
 from_ref TEXT NOT NULL, to_ref TEXT NOT NULL, relation_type TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rel_source ON relations(source_id);
CREATE TABLE IF NOT EXISTS runs (
 id TEXT PRIMARY KEY, created_at TEXT NOT NULL, configuration_json TEXT NOT NULL, summary_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS strategies (
 name TEXT PRIMARY KEY, trials INTEGER NOT NULL DEFAULT 0,
 reward_sum REAL NOT NULL DEFAULT 0, last_score REAL NOT NULL DEFAULT 0,
 definition_json TEXT NOT NULL DEFAULT '{}'
);
'''

def connect(workspace: str):
    p = Path(workspace)/'mcr_meta.sqlite'
    db = sqlite3.connect(str(p), timeout=90)
    db.row_factory = sqlite3.Row
    db.executescript('PRAGMA journal_mode=WAL; PRAGMA busy_timeout=90000; '+SCHEMA)
    return db

def sha_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()

def source_upsert(db, p:Path, digest:str, fmt:str, status:str='ok', note:str='') -> int:
    st=p.stat()
    db.execute('INSERT INTO sources(path,sha256,size_bytes,mtime_ns,fmt,status,note) VALUES(?,?,?,?,?,?,?) '
               'ON CONFLICT(path) DO UPDATE SET sha256=excluded.sha256,size_bytes=excluded.size_bytes, '
               'mtime_ns=excluded.mtime_ns,fmt=excluded.fmt,status=excluded.status,note=excluded.note',
               (str(p),digest,st.st_size,st.st_mtime_ns,fmt,status,note))
    return int(db.execute('SELECT id FROM sources WHERE path=?',(str(p),)).fetchone()['id'])

def add_dataset(db, source_id:int, name:str) -> int:
    db.execute('INSERT INTO datasets(source_id,group_name) VALUES(?,?)',(source_id,name))
    return int(db.execute('SELECT last_insert_rowid()').fetchone()[0])

def add_series(db, dataset_id:int, field:str) -> int:
    db.execute('INSERT INTO series(dataset_id,field) VALUES(?,?)',(dataset_id,field))
    return int(db.execute('SELECT last_insert_rowid()').fetchone()[0])

def manifest(db)->dict:
    return {r['path']:{'sha256':r['sha256'],'size':r['size_bytes'],'status':r['status']}
            for r in db.execute('SELECT * FROM sources ORDER BY path')}

def canonical_hash(obj:Any)->str:
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

# Conhecimento externo nao e executado; sao pistas/receitas candidatas.
KNOWLEDGE_SCHEMA='''CREATE TABLE IF NOT EXISTS external_knowledge (
 id INTEGER PRIMARY KEY, origin_path TEXT NOT NULL, origin_sha256 TEXT NOT NULL,
 kind TEXT NOT NULL, knowledge_id TEXT NOT NULL, payload_json TEXT NOT NULL,
 UNIQUE(origin_path,kind,knowledge_id)
); CREATE INDEX IF NOT EXISTS idx_knowledge_kind ON external_knowledge(kind);'''

def ensure_knowledge(db):db.executescript(KNOWLEDGE_SCHEMA)
