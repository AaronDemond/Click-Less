from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path

SYSTEM = "system"

@dataclass(frozen=True)
class Application:
    id: str
    name: str
    executable: str = ""
    icon_path: str = ""
    aliases: tuple[str, ...] = ()

@dataclass(frozen=True)
class Shortcut:
    id: str
    app_id: str
    keys: tuple[int, ...]
    action: str
    category: str = "Edit"
    frequency: float = 0.75
    muted: bool = False
    enabled: bool = True
    uses: int = 0


def data_directory() -> Path:
    override = os.environ.get("SHORTCUTMASTER_DATA_DIR")
    return Path(override) if override else Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ShortcutMaster"


class Store:
    def __init__(self, path: Path | str | None = None):
        path = Path(path) if path is not None else data_directory() / "shortcuts.sqlite3"
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS applications (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, executable TEXT NOT NULL, icon_path TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS app_aliases (
                app_id TEXT NOT NULL REFERENCES applications(id), executable TEXT NOT NULL COLLATE NOCASE,
                PRIMARY KEY(app_id,executable)
            );
            CREATE TABLE IF NOT EXISTS shortcuts (
                id TEXT PRIMARY KEY, app_id TEXT NOT NULL REFERENCES applications(id),
                keys TEXT NOT NULL, action TEXT NOT NULL, category TEXT NOT NULL,
                frequency REAL NOT NULL CHECK(frequency BETWEEN 0 AND 1),
                muted INTEGER NOT NULL, enabled INTEGER NOT NULL, uses INTEGER NOT NULL DEFAULT 0,
                UNIQUE(app_id, keys)
            );
            CREATE TABLE IF NOT EXISTS categories (
                app_id TEXT NOT NULL REFERENCES applications(id), name TEXT COLLATE NOCASE NOT NULL,
                PRIMARY KEY(app_id, name)
            );
            INSERT OR IGNORE INTO categories(app_id,name)
                SELECT app_id,category FROM shortcuts WHERE length(trim(category)) > 0;
            CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        ''')
        self.upsert_apps([Application(SYSTEM, "System Wide")])
        if not self.db.execute("SELECT 1 FROM metadata WHERE key='initialized'").fetchone():
            # Examples start disabled; checking a row starts practice.
            for keys, action, category in [((17,67),"Copy","Edit"), ((17,86),"Paste","Edit"),
                    ((17,90),"Undo","Edit"), ((18,9),"Switch Application","Window"),
                    ((91,68),"Show Desktop","Window")]:
                self.save(Shortcut(uuid.uuid4().hex, SYSTEM, keys, action, category, enabled=False))
            with self.db:
                self.db.execute("INSERT INTO metadata VALUES('initialized','1')")

    @staticmethod
    def _related_apps(a, b):
        if a.id == SYSTEM or b.id == SYSTEM or a.name.casefold().strip() != b.name.casefold().strip():
            return False
        pa, pb = Path(a.executable), Path(b.executable)
        if not a.executable or not b.executable:
            return False
        if os.path.normcase(a.executable) == os.path.normcase(b.executable):
            return True
        # Only merge related executables in the same installation; matching
        # names alone must not combine unrelated products or installations.
        def install_dir(p):
            parent=p.parent
            return parent.parent if re.fullmatch(r"\d+(?:\.\d+){1,5}", parent.name) else parent
        if os.path.normcase(str(install_dir(pa))) != os.path.normcase(str(install_dir(pb))):
            return False
        def stem(p):
            return re.sub(r"[ _-]*(launcher|client)$", "", p.stem.casefold())
        return stem(pa)==stem(pb)

    def merge_discovered_apps(self, apps):
        # Merge only when doing so cannot overwrite distinct shortcut records.
        self.upsert_apps(apps)
        existing=self.applications()
        remapped={}
        with self.db:
            for i, a in enumerate(existing):
                if a.id in remapped: continue
                for b in existing[i+1:]:
                    if b.id in remapped or not self._related_apps(a,b): continue
                    conflict=self.db.execute("SELECT 1 FROM shortcuts x JOIN shortcuts y ON x.keys=y.keys WHERE x.app_id=? AND y.app_id=? LIMIT 1",(a.id,b.id)).fetchone()
                    if conflict: continue
                    paths=[b.executable]+[r[0] for r in self.db.execute("SELECT executable FROM app_aliases WHERE app_id=?",(b.id,))]
                    self.db.executemany("INSERT OR IGNORE INTO app_aliases(app_id,executable) VALUES(?,?)",[(a.id,p) for p in paths if p])
                    self.db.execute("UPDATE shortcuts SET app_id=? WHERE app_id=?",(a.id,b.id))
                    self.db.execute("INSERT OR IGNORE INTO categories(app_id,name) SELECT ?,name FROM categories WHERE app_id=?",(a.id,b.id))
                    self.db.execute("DELETE FROM categories WHERE app_id=?",(b.id,))
                    self.db.execute("DELETE FROM app_aliases WHERE app_id=?",(b.id,))
                    self.db.execute("DELETE FROM applications WHERE id=?",(b.id,))
                    remapped[b.id]=a.id
            row=self.db.execute("SELECT value FROM metadata WHERE key='practice_settings'").fetchone()
            if row:
                settings=json.loads(row[0]); selected=settings.get('apps')
                if selected is not None:
                    settings['apps']=list(dict.fromkeys(remapped.get(x,x) for x in selected))
                    self.db.execute("UPDATE metadata SET value=? WHERE key='practice_settings'",(json.dumps(settings),))
        return remapped

    def upsert_apps(self, apps):
        with self.db:
            self.db.executemany('''INSERT INTO applications VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                name=excluded.name, executable=excluded.executable, icon_path=excluded.icon_path''',
                [(a.id,a.name,a.executable,a.icon_path) for a in apps])

    def applications(self):
        rows=self.db.execute("SELECT * FROM applications ORDER BY CASE WHEN id='system' THEN 0 ELSE 1 END, name COLLATE NOCASE").fetchall()
        return [Application(**dict(r), aliases=tuple(x[0] for x in self.db.execute("SELECT executable FROM app_aliases WHERE app_id=?",(r['id'],)))) for r in rows]

    def shortcuts(self):
        return [Shortcut(r['id'],r['app_id'],tuple(json.loads(r['keys'])),r['action'],r['category'],
                         r['frequency'],bool(r['muted']),bool(r['enabled']),r['uses'])
                for r in self.db.execute("SELECT * FROM shortcuts ORDER BY rowid")]

    def categories(self, app_id):
        defaults = ["Edit", "Window", "Commands", "View", "File", "Navigation", "General"]
        custom = [r[0] for r in self.db.execute(
            "SELECT name FROM categories WHERE app_id=? ORDER BY name COLLATE NOCASE", (app_id,))]
        seen = {name.casefold() for name in defaults}
        return defaults + [name for name in custom if name.casefold() not in seen]

    def add_category(self, app_id, name):
        name = name.strip()
        if not name:
            raise ValueError("Enter a category name.")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO categories(app_id,name) VALUES(?,?)", (app_id,name))
        return next(item for item in self.categories(app_id) if item.casefold() == name.casefold())

    def save(self, shortcut: Shortcut):
        self.save_many([shortcut])

    def save_many(self, shortcuts):
        with self.db:
            for shortcut in shortcuts:
                self._write_shortcut(shortcut)

    def _write_shortcut(self, shortcut):
        if not shortcut.keys or not shortcut.action.strip():
            raise ValueError("Record a shortcut and enter an action.")
        if not 0 <= shortcut.frequency <= 1:
            raise ValueError("Frequency must be between 0 and 100%.")
        self.db.execute('''INSERT INTO shortcuts VALUES(?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET app_id=excluded.app_id, keys=excluded.keys,
                action=excluded.action, category=excluded.category, frequency=excluded.frequency,
                muted=excluded.muted, enabled=excluded.enabled''',
                (shortcut.id,shortcut.app_id,json.dumps(list(shortcut.keys) if shortcut.keys[0] == -1 else sorted(shortcut.keys)),shortcut.action.strip(),
                 shortcut.category.strip() or "General",shortcut.frequency,int(shortcut.muted),
                 int(shortcut.enabled),shortcut.uses))
        self.db.execute("INSERT OR IGNORE INTO categories(app_id,name) VALUES(?,?)",
                            (shortcut.app_id, shortcut.category.strip() or "General"))

    def delete(self, shortcut_id):
        with self.db:
            self.db.execute("DELETE FROM shortcuts WHERE id=?", (shortcut_id,))

    def get_settings(self):
        defaults={"chance":0.5,"interval":5.0,"apps":None,"seconds":30,"visibility":"show"}
        row=self.db.execute("SELECT value FROM metadata WHERE key='practice_settings'").fetchone()
        if row:
            try: defaults.update(json.loads(row[0]))
            except (ValueError, TypeError): pass
        return defaults

    def save_settings(self, settings):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO metadata(key,value) VALUES('practice_settings',?)",(json.dumps(settings),))

    def increment(self, shortcut_id):
        with self.db:
            self.db.execute("UPDATE shortcuts SET uses=uses+1 WHERE id=?", (shortcut_id,))

    def close(self):
        self.db.close()

