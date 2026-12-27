from __future__ import annotations

import json
import os
import re
import sqlite3
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path

SYSTEM = "system"
DEFAULT_PRIORITY = 5
REFERENCE_CATEGORY = "Reference"
LEGACY_REFERENCE_CATEGORY = "Improper format"
REFERENCE_PREFIX = -3
MAX_AUTO_SEQUENCE = 3


def is_reference_category(name):
    return name.strip().casefold() in (REFERENCE_CATEGORY.casefold(), LEGACY_REFERENCE_CATEGORY.casefold())


def long_sequence(keys):
    # The -1 sequence marker is not a character.
    return len(keys) > MAX_AUTO_SEQUENCE + 1 and keys[0] == -1

class DuplicateShortcut(sqlite3.IntegrityError):
    """A key combination or action is already taken in this application."""


class AppChangeError(ValueError):
    """A Change app correction could not be saved."""


TRIAL_OUTCOMES = ("success", "fail", "reveal", "skip", "dismiss", "interrupt")
TRIAL_MODES = ("passive", "train")
TRIAL_VISIBILITY = ("hide", "reveal")


def format_recall_score(successes, attempts):
    """Return a two-decimal percentage, or the empty-state text when there are no trials."""
    if not attempts:
        return "no score"
    return f"{(100.0 * successes / attempts):.2f}%"


def canonical_keys(keys):
    if keys and keys[0] == REFERENCE_PREFIX:
        # A missing category can make a recognizable combination Finder-only.
        # Match it by the actual keys without changing the original display text.
        from .markdown_import import parse_keys
        try:
            return parse_keys("".join(map(chr, keys[1:])))
        except ValueError:
            return tuple(keys)
    if keys and keys[0] == -1:
        return tuple(keys)
    return tuple(sorted(keys))


def is_reference_keys(keys, sequence_override=False):
    keys = tuple(keys)
    return keys[:1] == (REFERENCE_PREFIX,) or (long_sequence(keys) and not sequence_override)


def practice_duplicate(left_keys, left_action, right_keys, right_action,
                       left_override=False, right_override=False):
    """Practice rows collide by canonical keys or exact action. References never do."""
    if is_reference_keys(left_keys, left_override) or is_reference_keys(right_keys, right_override):
        return False
    return (canonical_keys(left_keys) == canonical_keys(right_keys) or
            left_action.strip() == right_action.strip())


@dataclass(frozen=True)
class Application:
    id: str
    name: str
    executable: str = ""
    icon_path: str = ""
    aliases: tuple[str, ...] = ()
    user_named: bool = False

@dataclass(frozen=True)
class Shortcut:
    id: str
    app_id: str
    keys: tuple[int, ...]
    action: str
    category: str = "Edit"
    muted: bool = False
    enabled: bool = True
    uses: int = 0
    priority: int = DEFAULT_PRIORITY
    favorite: bool = False
    sequence_override: bool = False

    @property
    def reference_only(self):
        return self.keys[:1] == (REFERENCE_PREFIX,) or (long_sequence(self.keys) and not self.sequence_override)

    @property
    def display_keys(self):
        if self.reference_only:
            return (REFERENCE_PREFIX, *self.keys[1:])
        return self.keys

    def classified(self):
        if self.reference_only:
            return replace(self, category=REFERENCE_CATEGORY, enabled=False, muted=False, sequence_override=False)
        return self


def data_directory() -> Path:
    override = os.environ.get("CLICKLESS_DATA_DIR")
    return Path(override) if override else Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Clickless"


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
                muted INTEGER NOT NULL, enabled INTEGER NOT NULL, uses INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS shortcuts_by_action ON shortcuts(app_id, action);
            CREATE TABLE IF NOT EXISTS shortcut_usage (
                shortcut_id TEXT NOT NULL REFERENCES shortcuts(id) ON DELETE CASCADE,
                day TEXT NOT NULL, uses INTEGER NOT NULL,
                PRIMARY KEY(shortcut_id, day)
            );
            CREATE TABLE IF NOT EXISTS shortcut_usage_resets (
                shortcut_id TEXT NOT NULL REFERENCES shortcuts(id) ON DELETE CASCADE,
                day TEXT NOT NULL,
                PRIMARY KEY(shortcut_id, day)
            );
            CREATE TABLE IF NOT EXISTS categories (
                app_id TEXT NOT NULL REFERENCES applications(id), name TEXT COLLATE NOCASE NOT NULL,
                PRIMARY KEY(app_id, name)
            );
            INSERT OR IGNORE INTO categories(app_id,name)
                SELECT app_id,category FROM shortcuts WHERE length(trim(category)) > 0;
            CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS imports (
                id INTEGER PRIMARY KEY, app_id TEXT NOT NULL REFERENCES applications(id),
                filename TEXT NOT NULL, created TEXT DEFAULT (datetime('now','localtime')),
                new_categories TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS imported_rows (
                shortcut_id TEXT PRIMARY KEY REFERENCES shortcuts(id) ON DELETE CASCADE,
                batch INTEGER NOT NULL REFERENCES imports(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS practice_trials (
                id INTEGER PRIMARY KEY,
                shortcut_id TEXT NOT NULL REFERENCES shortcuts(id) ON DELETE CASCADE,
                mode TEXT NOT NULL CHECK(mode IN ('passive','train')),
                visibility TEXT NOT NULL CHECK(visibility IN ('hide','reveal')),
                started_at INTEGER NOT NULL,
                ended_at INTEGER NOT NULL,
                outcome TEXT NOT NULL CHECK(outcome IN ('success','fail','reveal','skip','dismiss','interrupt')),
                scored INTEGER NOT NULL CHECK(scored IN (0,1)),
                revealed INTEGER NOT NULL CHECK(revealed IN (0,1)),
                response_ms INTEGER NOT NULL,
                deadline_seconds INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS practice_trials_by_shortcut
                ON practice_trials(shortcut_id, mode);
            CREATE TABLE IF NOT EXISTS imported_trials (
                trial_id INTEGER PRIMARY KEY REFERENCES practice_trials(id) ON DELETE CASCADE,
                batch INTEGER NOT NULL REFERENCES imports(id) ON DELETE CASCADE
            );
        ''')
        app_columns = {row["name"] for row in self.db.execute("PRAGMA table_info(applications)")}
        if "user_named" not in app_columns:
            self.db.execute("""ALTER TABLE applications ADD COLUMN user_named INTEGER NOT NULL
                DEFAULT 0 CHECK(user_named IN (0,1))""")
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(shortcuts)")}
        if "frequency" in columns:
            self.db.execute("ALTER TABLE shortcuts DROP COLUMN frequency")
        if "priority" not in columns:
            self.db.execute(f"""ALTER TABLE shortcuts ADD COLUMN priority INTEGER NOT NULL
                DEFAULT {DEFAULT_PRIORITY} CHECK(typeof(priority) = 'integer' AND priority BETWEEN 1 AND 10)""")
        if "favorite" not in columns:
            self.db.execute("""ALTER TABLE shortcuts ADD COLUMN favorite INTEGER NOT NULL
                DEFAULT 0 CHECK(favorite IN (0,1))""")
        if "sequence_override" not in columns:
            self.db.execute("""ALTER TABLE shortcuts ADD COLUMN sequence_override INTEGER NOT NULL
                DEFAULT 0 CHECK(sequence_override IN (0,1))""")
        self._relax_shortcut_key_uniqueness()
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(shortcuts)")}
        if "created_at" not in columns:
            # Existing rows stay NULL so the scores window can show unknown.
            self.db.execute("ALTER TABLE shortcuts ADD COLUMN created_at TEXT")
        self.db.execute("""CREATE TABLE IF NOT EXISTS shortcut_usage_resets (
                shortcut_id TEXT NOT NULL REFERENCES shortcuts(id) ON DELETE CASCADE,
                day TEXT NOT NULL,
                PRIMARY KEY(shortcut_id, day)
            )""")
        self.upsert_apps([Application(SYSTEM, "System Wide")])
        with self.db:
            # Previous versions counted practice responses. Reset once per database.
            if self.db.execute("INSERT OR IGNORE INTO metadata VALUES('organic_usage_v1','1')").rowcount:
                self.db.execute("UPDATE shortcuts SET uses=0")
            if self.db.execute("INSERT OR IGNORE INTO metadata VALUES('shortcut_usage_v1','1')").rowcount:
                self._reset_usage()
            self.db.execute("UPDATE shortcuts SET enabled=0, muted=0 WHERE muted=1")
            # Keep the original key encoding, IDs and import history intact. An explicit
            # override survives future launches even when the row is temporarily disabled.
            self.db.execute("""UPDATE shortcuts SET category=?, enabled=0
                WHERE (category<>? OR enabled<>0) AND
                (json_extract(keys,'$[0]')=? OR (json_extract(keys,'$[0]')=-1
                 AND json_array_length(keys)>? AND sequence_override=0))""",
                (REFERENCE_CATEGORY,REFERENCE_CATEGORY,REFERENCE_PREFIX,MAX_AUTO_SEQUENCE+1))
            self.db.execute("DELETE FROM categories WHERE name=?", (LEGACY_REFERENCE_CATEGORY,))
            self.db.execute("""INSERT OR IGNORE INTO categories(app_id,name)
                SELECT app_id,category FROM shortcuts WHERE category=?""", (REFERENCE_CATEGORY,))
        if not self.db.execute("SELECT 1 FROM metadata WHERE key='initialized'").fetchone():
            # New catalogs start empty so the starter import can fill them.
            with self.db:
                self.db.execute("INSERT INTO metadata VALUES('initialized','1')")

    def _relax_shortcut_key_uniqueness(self):
        """Allow identical Reference encodings; practice uniqueness stays in Python."""
        row = self.db.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='shortcuts'").fetchone()
        if not row or "UNIQUE" not in row["sql"].upper():
            return
        self.db.execute("PRAGMA foreign_keys=OFF")
        try:
            self.db.executescript("""
                CREATE TABLE shortcuts_new (
                    id TEXT PRIMARY KEY, app_id TEXT NOT NULL REFERENCES applications(id),
                    keys TEXT NOT NULL, action TEXT NOT NULL, category TEXT NOT NULL,
                    muted INTEGER NOT NULL, enabled INTEGER NOT NULL, uses INTEGER NOT NULL DEFAULT 0,
                    priority INTEGER NOT NULL DEFAULT 5
                        CHECK(typeof(priority) = 'integer' AND priority BETWEEN 1 AND 10),
                    favorite INTEGER NOT NULL DEFAULT 0 CHECK(favorite IN (0,1)),
                    sequence_override INTEGER NOT NULL DEFAULT 0 CHECK(sequence_override IN (0,1))
                );
                INSERT INTO shortcuts_new
                    (id,app_id,keys,action,category,muted,enabled,uses,priority,favorite,sequence_override)
                    SELECT id,app_id,keys,action,category,muted,enabled,uses,priority,favorite,sequence_override
                    FROM shortcuts;
                DROP TABLE shortcuts;
                ALTER TABLE shortcuts_new RENAME TO shortcuts;
                CREATE INDEX IF NOT EXISTS shortcuts_by_action ON shortcuts(app_id, action);
            """)
        finally:
            self.db.execute("PRAGMA foreign_keys=ON")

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
        from .windows import product_version
        self.upsert_apps(apps)
        existing=self.applications()
        names=Counter(Path(a.executable).name.casefold() for a in existing)
        identities={a.id:product_version(a) for a in existing
                    if a.executable and names[Path(a.executable).name.casefold()]>1}
        existing.sort(key=lambda a: identities[a.id][1] if a.id in identities else (False,(),""),
                      reverse=True)
        remapped={}
        with self._shortcut_transaction():
            for i, a in enumerate(existing):
                if a.id in remapped: continue
                for b in existing[i+1:]:
                    if b.id in remapped: continue
                    versions=(a.id in identities and b.id in identities and
                              identities[a.id][0]==identities[b.id][0])
                    if not versions and (a.name.casefold()!=b.name.casefold() or not self._related_apps(a,b)): continue
                    conflicts=self._shortcut_conflicts(b.id, a.id)
                    for old_id, new_id in conflicts:
                        # Keep the preferred version's identity and settings. Its
                        # history owns the combined usage, including for import undo.
                        self._merge_shortcut_usage(old_id, new_id)
                        self.db.execute("DELETE FROM shortcuts WHERE id=?",(old_id,))
                    paths=[] if versions else [b.executable,*b.aliases]
                    if versions:
                        self.db.execute("DELETE FROM app_aliases WHERE app_id=? AND executable=?",(a.id,b.executable))
                    self.db.executemany("INSERT OR IGNORE INTO app_aliases(app_id,executable) VALUES(?,?)",[(a.id,p) for p in paths if p])
                    self.db.execute("UPDATE shortcuts SET app_id=? WHERE app_id=?",(a.id,b.id))
                    self.db.execute("UPDATE imports SET app_id=? WHERE app_id=?",(a.id,b.id))
                    self.db.execute("INSERT OR IGNORE INTO categories(app_id,name) SELECT ?,name FROM categories WHERE app_id=?",(a.id,b.id))
                    self.db.execute("DELETE FROM categories WHERE app_id=?",(b.id,))
                    self.db.execute("DELETE FROM app_aliases WHERE app_id=?",(b.id,))
                    self.db.execute("DELETE FROM applications WHERE id=?",(b.id,))
                    if b.user_named and not a.user_named:
                        self.db.execute("UPDATE applications SET name=?, user_named=1 WHERE id=?",
                                        (b.name, a.id))
                    remapped[b.id]=a.id
            # Older builds kept prior versions as aliases. A same-name
            # executable in a different version directory is not a launcher.
            for app in existing:
                for alias in app.aliases:
                    if Path(alias).name.casefold()==Path(app.executable).name.casefold():
                        self.db.execute("DELETE FROM app_aliases WHERE app_id=? AND executable=?",(app.id,alias))
            row=self.db.execute("SELECT value FROM metadata WHERE key='practice_settings'").fetchone()
            if row:
                settings=json.loads(row[0])
                for key in ("apps","last_apps"):
                    selected=settings.get(key)
                    if selected is not None:
                        settings[key]=list(dict.fromkeys(remapped.get(x,x) for x in selected))
                self.db.execute("UPDATE metadata SET value=? WHERE key='practice_settings'",(json.dumps(settings),))
            row=self.db.execute("SELECT value FROM metadata WHERE key='app_order'").fetchone()
            if row and remapped:
                try:
                    saved=json.loads(row[0])
                except ValueError:
                    saved=[]
                if isinstance(saved, list):
                    mapped=[]
                    for app_id in saved:
                        app_id=remapped.get(app_id, app_id)
                        if isinstance(app_id, str) and app_id not in mapped:
                            mapped.append(app_id)
                    self.db.execute("UPDATE metadata SET value=? WHERE key='app_order'",(json.dumps(mapped),))
            self._collapse_practice_duplicates()
        return remapped

    def _practice_rows(self, app_id):
        rows = []
        for row in self.db.execute(
                """SELECT rowid,id,keys,action,sequence_override FROM shortcuts
                   WHERE app_id=? ORDER BY rowid""", (app_id,)):
            keys = tuple(json.loads(row["keys"]))
            if is_reference_keys(keys, bool(row["sequence_override"])):
                continue
            rows.append(row)
        return rows

    def _shortcut_conflicts(self, old_app, new_app):
        """Choose one newer practice recipient per donor: keys and action, then action, then keys."""
        recipients = self._practice_rows(new_app)
        conflicts = []
        for row in self._practice_rows(old_app):
            keys = tuple(json.loads(row["keys"]))
            matches = [candidate for candidate in recipients
                       if practice_duplicate(keys, row["action"],
                                             json.loads(candidate["keys"]), candidate["action"],
                                             bool(row["sequence_override"]),
                                             bool(candidate["sequence_override"]))]
            if not matches:
                continue
            combination = canonical_keys(keys)
            keyed = [candidate for candidate in matches
                     if canonical_keys(json.loads(candidate["keys"])) == combination]
            named = [candidate for candidate in matches if candidate["action"] == row["action"]]
            chosen = next((candidate for candidate in keyed if candidate in named), None)
            target = (chosen or (named[0] if named else keyed[0]))["id"]
            conflicts.append((row["id"], target))
        return conflicts

    def _collapse_practice_duplicates(self):
        """Keep the newest practice row in each key/action group and transfer usage."""
        for app in self.applications():
            rows = self._practice_rows(app.id)
            parent = {row["id"]: row["id"] for row in rows}

            def find(shortcut_id):
                while parent[shortcut_id] != shortcut_id:
                    parent[shortcut_id] = parent[parent[shortcut_id]]
                    shortcut_id = parent[shortcut_id]
                return shortcut_id

            def union(left, right):
                left_root, right_root = find(left), find(right)
                if left_root != right_root:
                    parent[right_root] = left_root

            by_keys = {}
            by_action = {}
            for row in rows:
                combination = canonical_keys(json.loads(row["keys"]))
                if combination in by_keys:
                    union(row["id"], by_keys[combination])
                else:
                    by_keys[combination] = row["id"]
                action = row["action"]
                if action in by_action:
                    union(row["id"], by_action[action])
                else:
                    by_action[action] = row["id"]
            groups = {}
            for row in rows:
                groups.setdefault(find(row["id"]), []).append(row)
            for group in groups.values():
                if len(group) < 2:
                    continue
                winner = max(group, key=lambda row: row["rowid"])
                for loser in group:
                    if loser["id"] == winner["id"]:
                        continue
                    self._merge_shortcut_usage(loser["id"], winner["id"])
                    self.db.execute("DELETE FROM shortcuts WHERE id=?", (loser["id"],))

    def _merge_shortcut_usage(self, old_id, new_id):
        """Transfer counts inside the caller's transaction without synthesizing dates."""
        def add_counts(left, right):
            if any(type(value) is not int or value < 0 for value in (left, right)):
                raise ValueError("Shortcut usage must be a nonnegative whole number.")
            total = left + right
            if total >= 2**63:
                raise ValueError("Combined shortcut usage exceeds the supported count range.")
            return total

        old_uses = self.db.execute("SELECT uses FROM shortcuts WHERE id=?", (old_id,)).fetchone()[0]
        new_uses = self.db.execute("SELECT uses FROM shortcuts WHERE id=?", (new_id,)).fetchone()[0]
        total = add_counts(old_uses, new_uses)
        existing = dict(self.db.execute(
            "SELECT day,uses FROM shortcut_usage WHERE shortcut_id=?", (new_id,)))
        daily = [(day, add_counts(uses, existing.get(day, 0))) for day, uses in self.db.execute(
            "SELECT day,uses FROM shortcut_usage WHERE shortcut_id=?", (old_id,))]
        self.db.execute("UPDATE shortcuts SET uses=? WHERE id=?", (total, new_id))
        self.db.executemany("""INSERT INTO shortcut_usage(shortcut_id,day,uses) VALUES(?,?,?)
            ON CONFLICT(shortcut_id,day) DO UPDATE SET uses=excluded.uses""",
            ((new_id, day, uses) for day, uses in daily))
        self.db.execute("""INSERT OR IGNORE INTO shortcut_usage_resets(shortcut_id,day)
            SELECT ?, day FROM shortcut_usage_resets WHERE shortcut_id=?""", (new_id, old_id))
        self._merge_shortcut_trials(old_id, new_id)
        self._remap_cooldown_history(old_id, new_id)

    def _merge_shortcut_trials(self, old_id, new_id):
        """Move Score V1 trials onto the surviving shortcut inside the caller's transaction."""
        self.db.execute("UPDATE practice_trials SET shortcut_id=? WHERE shortcut_id=?", (new_id, old_id))

    def _remap_cooldown_history(self, old_id, new_id):
        """Keep each display entry and point merged shortcut IDs at the survivor."""
        history = self.cooldown_history()
        mapped = [new_id if shortcut_id == old_id else shortcut_id for shortcut_id in history]
        if mapped != history:
            self._write_cooldown_history(mapped)

    def upsert_apps(self, apps):
        with self.db:
            self.db.executemany('''INSERT INTO applications(id,name,executable,icon_path,user_named)
                VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                name=CASE WHEN applications.user_named THEN applications.name ELSE excluded.name END,
                executable=excluded.executable, icon_path=excluded.icon_path''',
                [(a.id,a.name,a.executable,a.icon_path,int(a.user_named)) for a in apps])

    def applications(self):
        rows=self.db.execute("SELECT * FROM applications ORDER BY CASE WHEN id='system' THEN 0 ELSE 1 END, name COLLATE NOCASE").fetchall()
        apps=[]
        for row in rows:
            data=dict(row)
            data["user_named"]=bool(data.get("user_named"))
            apps.append(Application(**data, aliases=tuple(x[0] for x in self.db.execute(
                "SELECT executable FROM app_aliases WHERE app_id=?",(row['id'],)))))
        return apps

    def change_application(self, app_id, name, executable=None, bind_app_id=None):
        """Rename an application and optionally bind it to a program file.

        Returns the surviving application ID. A bind that lands on an executable
        already owned by another app moves shortcuts onto that owner.
        """
        name = (name or "").strip()
        if not name:
            raise AppChangeError("Enter an application name.")
        if name.casefold() == "system wide":
            raise AppChangeError("That name is reserved.")
        apps = {app.id: app for app in self.applications()}
        source = apps.get(app_id)
        if source is None or app_id == SYSTEM:
            raise AppChangeError("Could not update this application. No shortcuts were changed.")
        target_path = source.executable
        if bind_app_id:
            bound = apps.get(bind_app_id)
            if bound is None or bound.id == SYSTEM:
                raise AppChangeError("Could not update this application. No shortcuts were changed.")
            if not bound.executable.strip():
                raise AppChangeError(f"“{bound.name}” has no program file. Browse for the program instead.")
            target_path = bound.executable
        elif executable is not None:
            target_path = self._validated_executable(executable)
        owner = None
        if target_path:
            wanted = os.path.normcase(os.path.normpath(target_path))
            owner = next((app for app in apps.values()
                          if app.id not in (SYSTEM, app_id) and app.executable
                          and os.path.normcase(os.path.normpath(app.executable)) == wanted), None)
        survivor_id = owner.id if owner else app_id
        try:
            with self._shortcut_transaction():
                if owner:
                    self._absorb_application(owner.id, source.id)
                elif target_path != source.executable:
                    icon = target_path or source.icon_path
                    self.db.execute("UPDATE applications SET executable=?, icon_path=? WHERE id=?",
                                    (target_path, icon, app_id))
                # The name submitted from the fix dialog always wins, including an
                # imported heading the user left unchanged. A browsed executable
                # must not replace that name with the destination app's label.
                self.db.execute("UPDATE applications SET name=?, user_named=1 WHERE id=?",
                                (name, survivor_id))
                self._collapse_practice_duplicates()
        except AppChangeError:
            raise
        except (OSError, sqlite3.Error, ValueError) as error:
            raise AppChangeError("Could not update this application. No shortcuts were changed.") from error
        return survivor_id

    def _validated_executable(self, path):
        path = os.path.normpath(os.path.expandvars(str(path).strip('"')))
        if Path(path).suffix.lower() != ".exe" or not Path(path).is_file():
            if Path(path).suffix.lower() == ".exe":
                raise AppChangeError("That program file is no longer available.")
            raise AppChangeError("Choose an existing .exe file.")
        return path

    def _absorb_application(self, survivor_id, donor_id):
        """Move one app's shortcuts onto another inside the caller's transaction."""
        conflicts = self._shortcut_conflicts(donor_id, survivor_id)
        for old_id, new_id in conflicts:
            self._merge_shortcut_usage(old_id, new_id)
            self.db.execute("DELETE FROM shortcuts WHERE id=?", (old_id,))
        donor = next(app for app in self.applications() if app.id == donor_id)
        survivor = next(app for app in self.applications() if app.id == survivor_id)
        paths = list(donor.aliases)
        if (donor.executable and survivor.executable
                and os.path.normcase(os.path.normpath(donor.executable))
                == os.path.normcase(os.path.normpath(survivor.executable))):
            paths.append(donor.executable)
        self.db.executemany("INSERT OR IGNORE INTO app_aliases(app_id,executable) VALUES(?,?)",
                            [(survivor_id, path) for path in paths if path])
        self.db.execute("UPDATE shortcuts SET app_id=? WHERE app_id=?", (survivor_id, donor_id))
        self.db.execute("UPDATE imports SET app_id=? WHERE app_id=?", (survivor_id, donor_id))
        self.db.execute("INSERT OR IGNORE INTO categories(app_id,name) SELECT ?,name FROM categories WHERE app_id=?",
                        (survivor_id, donor_id))
        self.db.execute("DELETE FROM categories WHERE app_id=?", (donor_id,))
        self.db.execute("DELETE FROM app_aliases WHERE app_id=?", (donor_id,))
        self.db.execute("DELETE FROM applications WHERE id=?", (donor_id,))
        self._remap_app_ids({donor_id: survivor_id})

    def _remap_app_ids(self, remapped):
        if not remapped:
            return
        row = self.db.execute("SELECT value FROM metadata WHERE key='practice_settings'").fetchone()
        if row:
            settings = json.loads(row[0])
            for key in ("apps", "last_apps"):
                selected = settings.get(key)
                if selected is not None:
                    settings[key] = list(dict.fromkeys(remapped.get(x, x) for x in selected))
            self.db.execute("UPDATE metadata SET value=? WHERE key='practice_settings'", (json.dumps(settings),))
        row = self.db.execute("SELECT value FROM metadata WHERE key='app_order'").fetchone()
        if not row:
            return
        try:
            saved = json.loads(row[0])
        except ValueError:
            return
        if isinstance(saved, list):
            mapped = []
            for app_id in saved:
                app_id = remapped.get(app_id, app_id)
                if isinstance(app_id, str) and app_id not in mapped:
                    mapped.append(app_id)
            self.db.execute("UPDATE metadata SET value=? WHERE key='app_order'", (json.dumps(mapped),))

    def missing_executable_apps(self):
        """Return catalog apps whose recorded executable file is not on disk.

        System Wide and other records with no executable stay out of this list.
        A missing file is not proof of an uninstall: an unplugged drive or a
        moved program looks the same until the user confirms removal.
        """
        return [app for app in self.applications()
                if app.id!=SYSTEM and app.executable.strip() and not Path(app.executable).is_file()]

    def remove_uninstalled_apps(self):
        """Delete applications whose executable file is no longer on disk.

        System Wide and other records with no executable stay. Callers that
        recognized a newer path for the same product must merge first, so
        those shortcuts are already on the version that still exists.
        """
        removed=[app.id for app in self.missing_executable_apps()]
        if not removed:
            return []
        with self.db:
            for app_id in removed:
                self.db.execute("DELETE FROM shortcuts WHERE app_id=?",(app_id,))
                self.db.execute("DELETE FROM categories WHERE app_id=?",(app_id,))
                self.db.execute("DELETE FROM app_aliases WHERE app_id=?",(app_id,))
                self.db.execute("DELETE FROM imports WHERE app_id=?",(app_id,))
                self.db.execute("DELETE FROM applications WHERE id=?",(app_id,))
            self._forget_app_ids(removed)
        return removed

    def _forget_app_ids(self, removed):
        removed=set(removed)
        row=self.db.execute("SELECT value FROM metadata WHERE key='practice_settings'").fetchone()
        if row:
            try:
                settings=json.loads(row[0])
            except (ValueError, TypeError):
                settings=None
            if isinstance(settings, dict):
                for key in ("apps","last_apps"):
                    selected=settings.get(key)
                    if isinstance(selected, list):
                        settings[key]=[app_id for app_id in selected if app_id not in removed]
                self.db.execute("UPDATE metadata SET value=? WHERE key='practice_settings'",(json.dumps(settings),))
        row=self.db.execute("SELECT value FROM metadata WHERE key='app_order'").fetchone()
        if not row:
            return
        try:
            saved=json.loads(row[0])
        except (ValueError, TypeError):
            return
        if isinstance(saved, list):
            saved=[app_id for app_id in saved if app_id not in removed]
            self.db.execute("UPDATE metadata SET value=? WHERE key='app_order'",(json.dumps(saved),))

    def shortcuts(self, include_references=False):
        rows = (Shortcut(r['id'],r['app_id'],tuple(json.loads(r['keys'])),r['action'],r['category'],
                         bool(r['muted']),bool(r['enabled']),r['uses'],r['priority'],bool(r['favorite']),
                         bool(r['sequence_override']))
                for r in self.db.execute("SELECT * FROM shortcuts ORDER BY rowid"))
        return [s for s in rows if include_references or not s.reference_only]

    def categories(self, app_id):
        """Category names stored for this application only.

        A new application has none until a shortcut is saved for it or the user
        adds one. Names come from this app's rows, not from a shared list.
        """
        custom = [r[0] for r in self.db.execute(
            "SELECT name FROM categories WHERE app_id=? ORDER BY name COLLATE NOCASE", (app_id,))]
        return [name for name in custom if name.strip() and not is_reference_category(name)]

    def add_category(self, app_id, name):
        name = name.strip()
        if not name:
            raise ValueError("Enter a category name.")
        if is_reference_category(name):
            raise ValueError("Reference is reserved for shortcuts excluded from practice.")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO categories(app_id,name) VALUES(?,?)", (app_id,name))
        return next(item for item in self.categories(app_id) if item.casefold() == name.casefold())

    def save(self, shortcut: Shortcut):
        self.save_many([shortcut])

    def _practice_conflict(self, shortcut, combination, action, check_keys, check_action):
        # Metadata-only batches need no per-row scan of the application's shortcuts.
        if not check_keys and not check_action:
            return
        for row in self._practice_rows(shortcut.app_id):
            if row["id"] == shortcut.id:
                continue
            other_keys = tuple(json.loads(row["keys"]))
            if check_keys and canonical_keys(other_keys) == combination:
                raise DuplicateShortcut("This application already has that key combination.")
            if check_action and row["action"] == action:
                raise DuplicateShortcut("This application already has that action description.")

    @contextmanager
    def _shortcut_transaction(self):
        with self.db:
            # Keep the duplicate checks and writes together, including across connections.
            if not self.db.in_transaction:
                self.db.execute("BEGIN IMMEDIATE")
            yield

    def save_many(self, shortcuts):
        created_at = self._added_timestamp()
        with self._shortcut_transaction():
            for shortcut in shortcuts:
                self._write_shortcut(shortcut.classified(), created_at)

    def save_starter_shortcuts(self, shortcuts):
        """Insert starter rows without recording an undoable import batch."""
        saved = []
        created_at = self._added_timestamp()
        with self._shortcut_transaction():
            for shortcut in shortcuts:
                try:
                    self._write_shortcut(shortcut.classified(), created_at)
                except DuplicateShortcut:
                    continue
                saved.append(shortcut.id)
        return saved

    def import_shortcuts(self, shortcuts, filename):
        """Commit shortcuts in one transaction, with one undo batch per application."""
        if not shortcuts:
            return None
        grouped = defaultdict(list)
        for shortcut in shortcuts:
            grouped[shortcut.app_id].append(shortcut)
        batches = []
        with self._shortcut_transaction():
            for app_id, group in grouped.items():
                batch = self._import_batch(app_id, group, filename)
                if batch is not None:
                    batches.append(batch)
        if not batches:
            return None
        return batches[0] if len(batches) == 1 else batches

    def imported_ids(self, batch):
        if isinstance(batch, (list, tuple)):
            ids = set()
            for item in batch:
                ids |= self.imported_ids(item)
            return ids
        return {r[0] for r in self.db.execute("SELECT shortcut_id FROM imported_rows WHERE batch=?", (batch,))}

    def import_backup(self, groups, filename):
        """Commit all selected apps together, keeping one undo entry per app."""
        imported = 0
        with self._shortcut_transaction():
            for app, rows in groups:
                shortcuts = []
                usage = {}
                trials = {}
                resets = {}
                for item in rows:
                    if isinstance(item, tuple) and len(item) == 4:
                        shortcut, history, shortcut_trials, shortcut_resets = item
                    elif isinstance(item, tuple) and len(item) == 3:
                        shortcut, history, shortcut_trials = item
                        shortcut_resets = ()
                    elif isinstance(item, tuple):
                        shortcut, history = item
                        shortcut_trials = ()
                        shortcut_resets = ()
                    else:
                        shortcut, history, shortcut_trials, shortcut_resets = item, (), (), ()
                    shortcuts.append(shortcut)
                    usage[shortcut.id] = history
                    trials[shortcut.id] = shortcut_trials
                    resets[shortcut.id] = shortcut_resets
                created = self.db.execute(
                    "INSERT OR IGNORE INTO applications(id,name,executable,icon_path,user_named) VALUES(?,?,?,?,?)",
                    (app.id, app.name, app.executable, app.icon_path, int(app.user_named))).rowcount
                if created:
                    self.db.executemany("INSERT OR IGNORE INTO app_aliases VALUES(?,?)",
                                        ((app.id, path) for path in app.aliases))
                batch = self._import_batch(app.id, shortcuts, filename, usage, trials, resets)
                if batch is not None:
                    imported += len(self.imported_ids(batch))
        return imported

    def _practice_conflict_id(self, shortcut):
        """Return the existing practice row that collides with this shortcut, if any."""
        if shortcut.reference_only:
            return None
        combination = canonical_keys(shortcut.keys)
        action = shortcut.action.strip()
        for row in self._practice_rows(shortcut.app_id):
            other_keys = tuple(json.loads(row["keys"]))
            if canonical_keys(other_keys) == combination or row["action"] == action:
                return row["id"]
        return None

    def _import_batch(self, app_id, shortcuts, filename, usage=None, trials=None, resets=None):
        existing = {r[0].casefold() for r in self.db.execute(
            "SELECT name FROM categories WHERE app_id=?", (app_id,))}
        added = []
        created = set()
        usage = usage or {}
        trials = trials or {}
        resets = resets or {}
        merged_trials = []
        created_at = self._added_timestamp()
        for s in shortcuts:
            s = s.classified()
            if s.app_id != app_id:
                raise ValueError("An import must contain shortcuts for one application.")
            if self.db.execute("SELECT 1 FROM shortcuts WHERE id=?", (s.id,)).fetchone():
                continue
            incoming = trials.get(s.id) or ()
            try:
                self._write_shortcut(s, created_at)
            except DuplicateShortcut:
                target = self._practice_conflict_id(s)
                if target:
                    merged_trials.extend(self._restore_trials(target, incoming))
                continue
            added.append(s.id)
            history = usage.get(s.id) or ()
            if history:
                self.db.executemany(
                    "INSERT INTO shortcut_usage(shortcut_id,day,uses) VALUES(?,?,?)",
                    ((s.id, day, uses) for day, uses in history))
            reset_days = resets.get(s.id) or ()
            if reset_days:
                self.db.executemany(
                    "INSERT INTO shortcut_usage_resets(shortcut_id,day) VALUES(?,?)",
                    ((s.id, day) for day in reset_days))
            merged_trials.extend(self._restore_trials(s.id, incoming))
            category = s.category.strip() or "General"
            if category.casefold() not in existing:
                created.add(category)
                existing.add(category.casefold())
        if not added and not merged_trials:
            return None
        batch = self.db.execute(
            "INSERT INTO imports(app_id,filename,new_categories) VALUES(?,?,?)",
            (app_id, filename, json.dumps(sorted(created)))).lastrowid
        if added:
            self.db.executemany("INSERT INTO imported_rows VALUES(?,?)", ((sid,batch) for sid in added))
        if merged_trials:
            self.db.executemany("INSERT INTO imported_trials(trial_id,batch) VALUES(?,?)",
                                ((trial_id, batch) for trial_id in merged_trials))
        return batch

    def import_history(self):
        return self.db.execute("""SELECT i.*, a.name, count(r.shortcut_id) AS remaining
            FROM imports i JOIN applications a ON a.id=i.app_id
            LEFT JOIN imported_rows r ON r.batch=i.id GROUP BY i.id ORDER BY i.id DESC""").fetchall()

    def undo_import(self, batch):
        with self.db:
            info = self.db.execute("SELECT * FROM imports WHERE id=?", (batch,)).fetchone()
            if not info:
                raise ValueError("This import has already been reverted.")
            self.db.execute("""DELETE FROM practice_trials WHERE id IN
                (SELECT trial_id FROM imported_trials WHERE batch=?)""", (batch,))
            removed = self.db.execute("""DELETE FROM shortcuts WHERE id IN
                (SELECT shortcut_id FROM imported_rows WHERE batch=?)""", (batch,)).rowcount
            for category in json.loads(info["new_categories"]):
                args = (info["app_id"], category)
                # Keep categories still used by other rows. If another import shares
                # one, let that import clean it up when the last user is removed.
                shared = self.db.execute("""SELECT i.id,i.new_categories FROM shortcuts s
                    JOIN imported_rows r ON r.shortcut_id=s.id JOIN imports i ON i.id=r.batch
                    WHERE s.app_id=? AND s.category=? COLLATE NOCASE AND i.app_id=s.app_id LIMIT 1""", args).fetchone()
                if shared:
                    names = json.loads(shared["new_categories"])
                    if category not in names:
                        self.db.execute("UPDATE imports SET new_categories=? WHERE id=?",
                                        (json.dumps(names+[category]), shared["id"]))
                else:
                    self.db.execute("""DELETE FROM categories WHERE app_id=? AND name=?
                        AND NOT EXISTS (SELECT 1 FROM shortcuts WHERE app_id=? AND category=? COLLATE NOCASE)""", args+args)
            self.db.execute("DELETE FROM imports WHERE id=?", (batch,))
        return removed

    def _added_timestamp(self):
        """Local timestamp shared by every shortcut inserted in one write."""
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")

    def catalog_stats(self):
        """Return catalog totals and the latest dated shortcut additions.

        `created_at` is NULL for shortcuts that already existed before timestamps
        were stored. Those rows do not count as a known last addition.
        """
        rows = list(self.db.execute("""
            SELECT s.action, s.uses, s.created_at, a.name AS app_name
            FROM shortcuts s
            JOIN applications a ON a.id = s.app_id
            ORDER BY a.name COLLATE NOCASE, s.action COLLATE NOCASE
        """))
        used = [row for row in rows if row["uses"] > 0]
        most_used = []
        if used:
            peak = max(row["uses"] for row in used)
            most_used = [
                {"action": row["action"], "app_name": row["app_name"], "uses": row["uses"]}
                for row in used if row["uses"] == peak
            ]
        dated = [row for row in rows if row["created_at"]]
        last_added = []
        last_added_at = None
        if dated:
            last_added_at = max(row["created_at"] for row in dated)
            last_added = [
                {"action": row["action"], "app_name": row["app_name"]}
                for row in dated if row["created_at"] == last_added_at
            ]
        return {
            "total": len(rows),
            "never_used": sum(1 for row in rows if row["uses"] == 0),
            "most_used": most_used,
            "last_added": last_added,
            "last_added_at": last_added_at,
        }

    def _write_shortcut(self, shortcut, created_at=None):
        if not shortcut.keys or not shortcut.action.strip():
            raise ValueError("Record a shortcut and enter an action.")
        if not shortcut.reference_only and is_reference_category(shortcut.category):
            raise ValueError("Choose a different category for a practice shortcut.")
        if type(shortcut.priority) is not int or not 1 <= shortcut.priority <= 10:
            raise ValueError("Priority must be a whole number from 1 to 10.")
        combination = canonical_keys(shortcut.keys)
        keys = json.dumps(shortcut.keys if shortcut.reference_only else combination)
        action = shortcut.action.strip()
        app_id = shortcut.app_id
        # Check only changed fields so legacy duplicates can still be managed.
        previous = self.db.execute("SELECT keys,action FROM shortcuts WHERE id=? AND app_id=?",
                                   (shortcut.id, app_id)).fetchone()
        if not shortcut.reference_only:
            self._practice_conflict(
                shortcut, combination, action,
                check_keys=not previous or previous["keys"] != keys,
                check_action=not previous or previous["action"] != action)
        self.db.execute('''INSERT INTO shortcuts
                (id,app_id,keys,action,category,muted,enabled,uses,priority,favorite,sequence_override,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET app_id=excluded.app_id, keys=excluded.keys,
                action=excluded.action, category=excluded.category,
                muted=excluded.muted, enabled=excluded.enabled, priority=excluded.priority,
                favorite=excluded.favorite, sequence_override=excluded.sequence_override''',
                (shortcut.id,app_id,keys,action,
                 shortcut.category.strip() or "General",int(shortcut.muted),
                 int(shortcut.enabled),shortcut.uses,shortcut.priority,int(shortcut.favorite),
                 int(shortcut.sequence_override and long_sequence(shortcut.keys)),
                 created_at or self._added_timestamp()))
        self.db.execute("INSERT OR IGNORE INTO categories(app_id,name) VALUES(?,?)",
                            (shortcut.app_id, shortcut.category.strip() or "General"))

    def delete(self, shortcut_id):
        self.delete_many([shortcut_id])

    def delete_many(self, ids):
        with self.db:
            used = []
            for sid in ids:
                row = self.db.execute(
                    "SELECT app_id, category FROM shortcuts WHERE id=?", (sid,)).fetchone()
                if row:
                    used.append((row["app_id"], row["category"]))
            self.db.executemany("DELETE FROM shortcuts WHERE id=?", ((sid,) for sid in ids))
            seen = set()
            for app_id, category in used:
                key = (app_id, category.casefold())
                if key in seen:
                    continue
                seen.add(key)
                # Drop the name only when this application no longer has a shortcut in it.
                self.db.execute("""DELETE FROM categories WHERE app_id=? AND name=? COLLATE NOCASE
                    AND NOT EXISTS (SELECT 1 FROM shortcuts
                        WHERE app_id=? AND category=? COLLATE NOCASE)""",
                    (app_id, category, app_id, category))

    def set_enabled(self, ids, enabled):
        with self.db:
            self.db.executemany("UPDATE shortcuts SET enabled=? WHERE id=? AND category<>?",
                                ((int(enabled),sid,REFERENCE_CATEGORY) for sid in ids))

    def get_settings(self):
        defaults={"chance":0.5,"interval":5.0,"apps":None,"seconds":30,"visibility":"show"}
        row=self.db.execute("SELECT value FROM metadata WHERE key='practice_settings'").fetchone()
        if row:
            try: defaults.update(json.loads(row[0]))
            except (ValueError, TypeError): pass
        return defaults

    def get_reminder_geometry(self):
        row=self.db.execute("SELECT value FROM metadata WHERE key='reminder_geometry'").fetchone()
        if row:
            try:
                x,y,width,height=json.loads(row[0])
                if all(type(v) is int and abs(v)<1000000 for v in (x,y,width,height)) and width>0 and height>0:
                    return x,y,width,height
            except (ValueError, TypeError):
                pass
        return None

    def save_reminder_geometry(self, geometry):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO metadata VALUES('reminder_geometry',?)",(json.dumps(geometry),))

    def get_colors(self):
        row=self.db.execute("SELECT value FROM metadata WHERE key='colors'").fetchone()
        try:
            colors = json.loads(row[0]) if row else {}
        except ValueError:
            return {}
        return colors if isinstance(colors, dict) else {}

    def get_large_mode(self):
        row = self.db.execute("SELECT value FROM metadata WHERE key='large_mode'").fetchone()
        return bool(row and row[0] == "1")

    def save_large_mode(self, enabled):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO metadata VALUES('large_mode',?)",
                            ("1" if enabled else "0",))

    def get_color_scheme(self):
        row = self.db.execute("SELECT value FROM metadata WHERE key='color_scheme'").fetchone()
        return row[0] if row else None

    def save_color_scheme(self, scheme, colors=None):
        # A preset switch must leave the user's custom palette intact.
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO metadata VALUES('color_scheme',?)", (scheme,))
            if colors is not None:
                self.db.execute("INSERT OR REPLACE INTO metadata VALUES('colors',?)", (json.dumps(colors),))

    def save_colors(self, colors):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO metadata VALUES('colors',?)",(json.dumps(colors),))

    def save_settings(self, settings):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO metadata(key,value) VALUES('practice_settings',?)",(json.dumps(settings),))

    def mixed_trial_stats(self, shortcut_ids, recent_n=None):
        """Return mixed Score V1 successes and attempts for Adaptive Selection V1.

        Lifetime uses every stored hidden Passive trial and Train hard-mode trial.
        Recent uses that shortcut's last N mixed trials by start time.
        """
        detailed = self.practice_score_stats(shortcut_ids, recent_n)
        key = "lifetime" if recent_n is None else "window"
        return {shortcut_id: detailed[shortcut_id][key] for shortcut_id in detailed}

    def practice_score_stats(self, shortcut_ids, recent_n=None):
        """Return lifetime and selected-window mixed counts for the requested IDs.

        A successful read with no trials is (0, 0). The mapping includes every
        requested ID. Recent uses started_at DESC, id DESC, matching mixed_trial_stats.
        """
        ids = list(dict.fromkeys(shortcut_ids))
        stats = {shortcut_id: {"lifetime": (0, 0), "window": (0, 0)} for shortcut_id in ids}
        if not ids:
            return stats
        for offset in range(0, len(ids), 400):
            batch = ids[offset:offset + 400]
            placeholders = ",".join("?" for _ in batch)
            if recent_n is None:
                rows = self.db.execute(
                    f"""SELECT shortcut_id, COALESCE(SUM(scored),0), COUNT(*)
                        FROM practice_trials WHERE shortcut_id IN ({placeholders})
                        GROUP BY shortcut_id""", batch).fetchall()
                for shortcut_id, successes, attempts in rows:
                    pair = (int(successes), int(attempts))
                    stats[shortcut_id] = {"lifetime": pair, "window": pair}
                continue
            rows = self.db.execute(
                f"""WITH ranked AS (
                        SELECT shortcut_id, scored,
                               ROW_NUMBER() OVER (
                                   PARTITION BY shortcut_id
                                   ORDER BY started_at DESC, id DESC
                               ) AS position
                        FROM practice_trials
                        WHERE shortcut_id IN ({placeholders})
                    )
                    SELECT shortcut_id,
                           COUNT(*) AS lifetime_attempts,
                           COALESCE(SUM(scored),0) AS lifetime_successes,
                           SUM(CASE WHEN position <= ? THEN scored ELSE 0 END) AS successes,
                           SUM(CASE WHEN position <= ? THEN 1 ELSE 0 END) AS attempts
                    FROM ranked
                    GROUP BY shortcut_id""",
                (*batch, int(recent_n), int(recent_n))).fetchall()
            for shortcut_id, lifetime_attempts, lifetime_successes, successes, attempts in rows:
                stats[shortcut_id] = {
                    "lifetime": (int(lifetime_successes), int(lifetime_attempts)),
                    "window": (int(successes), int(attempts)),
                }
        return stats

    def cooldown_history(self):
        """Return recently displayed shortcut IDs for shared Passive/Train cooldown."""
        row = self.db.execute("SELECT value FROM metadata WHERE key='selection_cooldown'").fetchone()
        if not row:
            return []
        try:
            history = json.loads(row[0])
        except (TypeError, ValueError):
            return []
        if not isinstance(history, list):
            return []
        return [shortcut_id for shortcut_id in history if isinstance(shortcut_id, str) and shortcut_id]

    def _write_cooldown_history(self, history):
        from .selection import COOLDOWN_HISTORY_LIMIT
        trimmed = [shortcut_id for shortcut_id in history if isinstance(shortcut_id, str) and shortcut_id]
        trimmed = trimmed[-COOLDOWN_HISTORY_LIMIT:]
        self.db.execute(
            "INSERT OR REPLACE INTO metadata(key,value) VALUES('selection_cooldown',?)",
            (json.dumps(trimmed),))

    def save_cooldown_history(self, history):
        with self.db:
            self._write_cooldown_history(history)

    def catalog_view(self):
        row = self.db.execute("SELECT value FROM metadata WHERE key='catalog_view'").fetchone()
        if not row:
            return None
        try:
            view = json.loads(row[0])
        except (TypeError, ValueError):
            return None
        if not isinstance(view, dict) or not isinstance(view.get("grouped"), bool):
            return None
        for key in ("selected", "folded", "expanded"):
            ids = view.get(key)
            if not isinstance(ids, list) or not all(isinstance(app_id, str) for app_id in ids):
                return None
        return view

    def save_catalog_view(self, selected, folded, grouped, expanded):
        view = dict(selected=selected, folded=sorted(folded), grouped=grouped, expanded=sorted(expanded))
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO metadata(key,value) VALUES('catalog_view',?)",
                (json.dumps(view),))

    def app_order(self):
        row=self.db.execute("SELECT value FROM metadata WHERE key='app_order'").fetchone()
        if not row:
            return []
        try:
            order=json.loads(row[0])
        except ValueError:
            return []
        if not isinstance(order, list):
            return []
        return [app_id for app_id in order if isinstance(app_id, str)]

    def save_app_order(self, order):
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO metadata(key,value) VALUES('app_order',?)",
                (json.dumps([app_id for app_id in order if isinstance(app_id, str)]),))

    def _reset_usage(self):
        """Start the graph and lifetime counter together, once per database."""
        self.db.execute("UPDATE shortcuts SET uses=0 WHERE uses<>0")
        self.db.execute("DELETE FROM shortcut_usage")
        # Older installations also tracked commands by application and command
        # name. Clear their counts without changing reminder preferences.
        tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "daily_usage" in tables:
            self.db.execute("DELETE FROM daily_usage")
        if "habits" in tables:
            self.db.execute("UPDATE habits SET clicks=0, presses=0")
        if "retired_shortcuts" in tables:
            self.db.execute("""UPDATE retired_shortcuts SET original=json_set(original,'$.uses',0)
                WHERE json_extract(original,'$.uses')<>0""")
        if "shortcut_usage_resets" in tables:
            self.db.execute("DELETE FROM shortcut_usage_resets")

    def increment(self, shortcut_id, day=None):
        day = day or date.today()
        with self.db:
            if self.db.execute("UPDATE shortcuts SET uses=uses+1 WHERE id=?", (shortcut_id,)).rowcount:
                self.db.execute("""INSERT INTO shortcut_usage(shortcut_id,day,uses) VALUES(?,?,1)
                    ON CONFLICT(shortcut_id,day) DO UPDATE SET uses=uses+1""",
                    (shortcut_id, day.isoformat()))

    def reset_times_used(self, shortcut_ids=None, app_ids=None, day=None):
        """Set catalog Times Used to 0 and keep daily graph history.

        Shortcuts already at 0 are skipped and do not receive a reset marker.
        """
        day = (day or date.today()).isoformat()
        clauses = ["uses>0"]
        args = []
        if shortcut_ids is not None:
            ids = [shortcut_id for shortcut_id in shortcut_ids if shortcut_id]
            if not ids:
                return []
            clauses.append(f"id IN ({','.join('?' * len(ids))})")
            args.extend(ids)
        if app_ids is not None:
            apps = [app_id for app_id in app_ids if app_id]
            if not apps:
                return []
            clauses.append(f"app_id IN ({','.join('?' * len(apps))})")
            args.extend(apps)
        with self.db:
            rows = self.db.execute(
                f"SELECT id FROM shortcuts WHERE {' AND '.join(clauses)}", args).fetchall()
            reset_ids = [row[0] for row in rows]
            if not reset_ids:
                return []
            placeholders = ",".join("?" * len(reset_ids))
            self.db.execute(f"UPDATE shortcuts SET uses=0 WHERE id IN ({placeholders})", reset_ids)
            self.db.executemany(
                "INSERT OR IGNORE INTO shortcut_usage_resets(shortcut_id,day) VALUES(?,?)",
                ((shortcut_id, day) for shortcut_id in reset_ids))
        return reset_ids

    def stored_usage(self):
        """Return stored daily counts keyed by shortcut ID, omitting unused gap days."""
        history = {}
        for shortcut_id, day, uses in self.db.execute(
                "SELECT shortcut_id, day, uses FROM shortcut_usage ORDER BY shortcut_id, day"):
            history.setdefault(shortcut_id, []).append((day, uses))
        return history

    def stored_resets(self):
        """Return stored Times Used reset days keyed by shortcut ID."""
        resets = {}
        for shortcut_id, day in self.db.execute(
                "SELECT shortcut_id, day FROM shortcut_usage_resets ORDER BY shortcut_id, day"):
            resets.setdefault(shortcut_id, []).append(day)
        return resets

    def usage_reset_days(self, shortcut_id):
        """Return the calendar days when Times Used was reset for one shortcut."""
        return [date.fromisoformat(row[0]) for row in self.db.execute(
            "SELECT day FROM shortcut_usage_resets WHERE shortcut_id=? ORDER BY day",
            (shortcut_id,))]

    def usage_history(self, shortcut_id, days=None, *, today=None, start=None):
        """Return consecutive local dates through today. All time starts at first use or reset."""
        today = today or date.today()
        query_start = today - timedelta(days=days-1) if days is not None else date.min
        rows = self.db.execute("""SELECT day,uses FROM shortcut_usage
            WHERE shortcut_id=? AND day BETWEEN ? AND ? ORDER BY day""",
            (shortcut_id, query_start.isoformat(), today.isoformat()))
        counts = {date.fromisoformat(day): uses for day, uses in rows}
        if days is None:
            starts = []
            if counts:
                starts.append(next(iter(counts)))
            reset_days = [day for day in self.usage_reset_days(shortcut_id) if day <= today]
            if reset_days:
                starts.append(reset_days[0])
            if start is not None and start <= today:
                starts.append(start)
            first = min(starts) if starts else today
        else:
            first = query_start
        history = []
        for offset in range((today - first).days + 1):
            day = first + timedelta(days=offset)
            history.append((day, counts.get(day, 0)))
        return history

    def recall_history(self, shortcut_id=None, days=None, *, today=None):
        """Return days with scored attempts as (successes, attempts) for each mode."""
        today = today or date.today()
        end = today.isoformat()
        begin = (today - timedelta(days=days - 1)).isoformat() if days else "0001-01-01"
        where = "WHERE shortcut_id=?" if shortcut_id is not None else ""
        args = (shortcut_id, begin, end) if shortcut_id is not None else (begin, end)
        history = {"passive": {}, "train": {}}
        for day, mode, successes, attempts in self.db.execute(
                f"""SELECT date(started_at/1000, 'unixepoch', 'localtime') AS day,
                           mode, SUM(scored), COUNT(*)
                    FROM practice_trials
                    {where}
                    GROUP BY day, mode
                    HAVING day BETWEEN ? AND ?
                    ORDER BY day""", args):
            if not day or mode not in history:
                continue
            history[mode][date.fromisoformat(day)] = (int(successes or 0), int(attempts))
        return history

    def record_trial(self, shortcut_id, mode, visibility, started_at, ended_at, outcome,
                     revealed, response_ms, deadline_seconds):
        """Store one finished Score V1 trial. The trial ID is the Unix-millisecond start time."""
        trial = self._validated_trial(
            started_at, shortcut_id, mode, visibility, started_at, ended_at, outcome,
            revealed, response_ms, deadline_seconds)
        if not self.db.execute("SELECT 1 FROM shortcuts WHERE id=?", (shortcut_id,)).fetchone():
            raise ValueError("This shortcut is no longer in the catalog.")
        with self.db:
            self.db.execute("""INSERT INTO practice_trials(
                    id,shortcut_id,mode,visibility,started_at,ended_at,outcome,scored,revealed,
                    response_ms,deadline_seconds) VALUES(?,?,?,?,?,?,?,?,?,?,?)""", trial)
        return trial[0]

    def stored_trials(self):
        """Return stored Score V1 trials keyed by shortcut ID."""
        history = {}
        for row in self.db.execute("""SELECT id,shortcut_id,mode,visibility,started_at,ended_at,
                outcome,scored,revealed,response_ms,deadline_seconds
                FROM practice_trials ORDER BY shortcut_id, started_at, id"""):
            history.setdefault(row["shortcut_id"], []).append({
                "id": row["id"], "mode": row["mode"], "visibility": row["visibility"],
                "started_at": row["started_at"], "ended_at": row["ended_at"],
                "outcome": row["outcome"], "scored": row["scored"], "revealed": row["revealed"],
                "response_ms": row["response_ms"], "deadline_seconds": row["deadline_seconds"],
            })
        return history

    def recall_score(self, mode, shortcut_id=None):
        """Return successes and attempts for one Score V1 mode, optionally for one shortcut."""
        if mode not in TRIAL_MODES:
            raise ValueError("Score mode must be passive or train.")
        if shortcut_id is None:
            row = self.db.execute(
                "SELECT COALESCE(SUM(scored),0), COUNT(*) FROM practice_trials WHERE mode=?",
                (mode,)).fetchone()
        else:
            row = self.db.execute(
                """SELECT COALESCE(SUM(scored),0), COUNT(*) FROM practice_trials
                   WHERE mode=? AND shortcut_id=?""", (mode, shortcut_id)).fetchone()
        return int(row[0]), int(row[1])

    def _restore_trials(self, shortcut_id, trials):
        """Insert backup trials that are not already stored. Return the inserted IDs."""
        inserted = []
        for item in trials:
            trial = self._validated_trial(
                item["id"], shortcut_id, item["mode"], item["visibility"], item["started_at"],
                item["ended_at"], item["outcome"], item["revealed"], item["response_ms"],
                item["deadline_seconds"], scored=item["scored"])
            if self.db.execute("SELECT 1 FROM practice_trials WHERE id=?", (trial[0],)).fetchone():
                continue
            self.db.execute("""INSERT INTO practice_trials(
                    id,shortcut_id,mode,visibility,started_at,ended_at,outcome,scored,revealed,
                    response_ms,deadline_seconds) VALUES(?,?,?,?,?,?,?,?,?,?,?)""", trial)
            inserted.append(trial[0])
        return inserted

    def _validated_trial(self, trial_id, shortcut_id, mode, visibility, started_at, ended_at,
                         outcome, revealed, response_ms, deadline_seconds, scored=None):
        if type(trial_id) is not int or trial_id < 0 or trial_id >= 2**63:
            raise ValueError("Trial ID must be a Unix-millisecond start time.")
        if type(started_at) is not int or started_at != trial_id:
            raise ValueError("Trial start time must match the trial ID.")
        if type(ended_at) is not int or ended_at < 0 or ended_at >= 2**63:
            raise ValueError("Trial end time must be a Unix timestamp.")
        if mode not in TRIAL_MODES:
            raise ValueError("Trial mode must be passive or train.")
        if visibility not in TRIAL_VISIBILITY:
            raise ValueError("Trial visibility must be hide or reveal.")
        if outcome not in TRIAL_OUTCOMES:
            raise ValueError("Trial outcome is not recognized.")
        if type(revealed) is bool:
            revealed = int(revealed)
        if revealed not in (0, 1):
            raise ValueError("Trial revealed flag must be 0 or 1.")
        expected = 1 if outcome == "success" else 0
        if scored is None:
            scored = expected
        elif type(scored) is bool:
            scored = int(scored)
        if scored not in (0, 1) or scored != expected:
            raise ValueError("Trial scored flag must be 1 only for a hidden success.")
        if outcome == "success" and revealed:
            raise ValueError("A successful trial cannot be revealed.")
        if outcome == "reveal" and not revealed:
            raise ValueError("A reveal outcome requires the shortcut to have been revealed.")
        if mode == "train" and (visibility != "hide" or outcome == "reveal"):
            raise ValueError("Train trials are hard-mode hidden prompts.")
        if type(response_ms) is not int or response_ms < 0:
            raise ValueError("Trial response time must be a nonnegative whole number of milliseconds.")
        if type(deadline_seconds) is not int or deadline_seconds < 1:
            raise ValueError("Trial deadline must be a positive whole number of seconds.")
        if not isinstance(shortcut_id, str) or not shortcut_id:
            raise ValueError("Trial shortcut ID is missing.")
        return (trial_id, shortcut_id, mode, visibility, started_at, ended_at, outcome,
                scored, revealed, response_ms, deadline_seconds)

    def close(self):
        self.db.close()

