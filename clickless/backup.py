"""Versioned Markdown backups. Ordinary Markdown still uses the table importer."""
from collections import defaultdict
from dataclasses import asdict
from datetime import date
import json
from pathlib import PureWindowsPath
import uuid

from markdown_it import MarkdownIt

from .storage import Application, Shortcut, SYSTEM, REFERENCE_PREFIX, long_sequence
from .windows import key_labels


TITLE = "# Click Less backup"
MARKER_V1 = "<!-- Click Less backup v1\n"
MARKER = "<!-- Click Less backup v2\n"
MARKER_V3 = "<!-- Click Less backup v3\n"
MARKER_V4 = "<!-- Click Less backup v4\n"
END = "\n-->"
TRIAL_OUTCOMES = {"success", "fail", "reveal", "skip", "dismiss", "interrupt"}


def _cell(text):
    """Keep user text inside one table cell, even for Markdown or raw HTML."""
    return "".join(f"&#{ord(c)};" if c in "\\|*_\x60[]<>~&\r\n" else c for c in text)


def format_backup(apps, shortcuts, usage=None, trials=None, resets=None):
    """Only include the requested apps. Keep exact key codes for ambiguous labels."""
    usage = usage or {}
    trials = trials or {}
    resets = resets or {}
    grouped = defaultdict(list)
    for row in shortcuts:
        grouped[row.app_id].append(row)
    lines = [TITLE, "", "Use **Import** in Click Less to restore this file.", ""]
    records = []
    for app in apps:
        if not grouped[app.id]:
            continue
        lines.extend([f"# {_cell(app.name)}", "",
                      "| Shortcut | Action | Category | Enabled | Favorite | Priority | Times used |",
                      "| --- | --- | --- | --- | --- | ---: | ---: |"])
        rows = []
        for row in grouped[app.id]:
            keys = ("" if row.keys[0] == -1 else "+").join(key_labels(row.display_keys))
            values = (keys, row.action, row.category, "Yes" if row.enabled else "No",
                      "Yes" if row.favorite else "No", str(row.priority), str(row.uses))
            lines.append("| " + " | ".join(map(_cell, values)) + " |")
            data = asdict(row)
            del data["id"], data["app_id"]
            data["usage_history"] = [
                {"day": day, "uses": uses} for day, uses in usage.get(row.id, ())]
            data["practice_trials"] = [dict(trial) for trial in trials.get(row.id, ())]
            data["usage_resets"] = list(resets.get(row.id, ()))
            rows.append(data)
        lines.append("")
        records.append(dict(id=app.id, name=app.name, executable=app.executable,
                            aliases=app.aliases, shortcuts=rows))
    if not records:
        raise ValueError("Select at least one application with shortcuts.")
    # A Markdown comment keeps the restore data out of rendered views. Escape
    # hyphens in strings so even a literal '-->' cannot close it prematurely.
    payload = json.dumps(records, ensure_ascii=False).replace("--", r"\u002d\u002d")
    return "\n".join(lines) + "\n" + MARKER_V4 + payload + END + "\n"


def _text(value):
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        raise ValueError
    value.encode("utf-8")
    return value


def _path(value):
    # Imported executable paths feed the Windows shell icon provider. Do not
    # let a document direct it to a network share or device namespace.
    path = PureWindowsPath(_text(value))
    if path.suffix.lower() != ".exe" or value.startswith(("\\", "/")):
        raise ValueError
    return value


def _usage_history(value, total, *, allow_reset=False):
    """Validate dated counts and keep them independent from any undated remainder."""
    if not isinstance(value, list):
        raise ValueError
    history = []
    seen = set()
    daily_sum = 0
    for item in value:
        if not isinstance(item, dict):
            raise ValueError
        day = item["day"]
        uses = item["uses"]
        if not isinstance(day, str):
            raise ValueError
        parsed = date.fromisoformat(day)
        if parsed.isoformat() != day or day in seen:
            raise ValueError
        if type(uses) is not int or not 1 <= uses < 2**63:
            raise ValueError
        seen.add(day)
        daily_sum += uses
        if daily_sum >= 2**63:
            raise ValueError
        history.append((day, uses))
    if daily_sum > total and not allow_reset:
        raise ValueError
    return history


def _usage_resets(value):
    """Validate unique calendar days when Times Used was reset."""
    if not isinstance(value, list):
        raise ValueError
    resets = []
    seen = set()
    for day in value:
        if not isinstance(day, str):
            raise ValueError
        parsed = date.fromisoformat(day)
        if parsed.isoformat() != day or day in seen:
            raise ValueError
        seen.add(day)
        resets.append(day)
    return resets


def _practice_trials(value):
    """Validate Score V1 trial rows. Missing history is handled by the caller."""
    if not isinstance(value, list):
        raise ValueError
    trials = []
    seen = set()
    for item in value:
        if not isinstance(item, dict):
            raise ValueError
        trial_id = item["id"]
        started_at = item["started_at"]
        ended_at = item["ended_at"]
        mode = item["mode"]
        visibility = item["visibility"]
        outcome = item["outcome"]
        scored = item["scored"]
        revealed = item["revealed"]
        response_ms = item["response_ms"]
        deadline_seconds = item["deadline_seconds"]
        if type(trial_id) is not int or trial_id < 0 or trial_id >= 2**63 or trial_id in seen:
            raise ValueError
        if type(started_at) is not int or started_at != trial_id:
            raise ValueError
        if type(ended_at) is not int or ended_at < 0 or ended_at >= 2**63:
            raise ValueError
        if mode not in ("passive", "train") or visibility not in ("hide", "reveal"):
            raise ValueError
        if outcome not in TRIAL_OUTCOMES:
            raise ValueError
        if type(scored) is not int or scored not in (0, 1) or scored != (1 if outcome == "success" else 0):
            raise ValueError
        if type(revealed) is not int or revealed not in (0, 1):
            raise ValueError
        if outcome == "success" and revealed:
            raise ValueError
        if outcome == "reveal" and not revealed:
            raise ValueError
        if mode == "train" and (visibility != "hide" or outcome == "reveal"):
            raise ValueError
        if type(response_ms) is not int or response_ms < 0:
            raise ValueError
        if type(deadline_seconds) is not int or deadline_seconds < 1:
            raise ValueError
        seen.add(trial_id)
        trials.append({
            "id": trial_id, "mode": mode, "visibility": visibility, "started_at": started_at,
            "ended_at": ended_at, "outcome": outcome, "scored": scored, "revealed": revealed,
            "response_ms": response_ms, "deadline_seconds": deadline_seconds,
        })
    return trials


def _shortcut(app_id, data, version):
    payload = dict(data)
    raw_history = payload.pop("usage_history", None)
    raw_trials = payload.pop("practice_trials", None)
    raw_resets = payload.pop("usage_resets", None)
    keys = payload["keys"]
    if not isinstance(keys, list) or not keys or any(type(k) is not int for k in keys):
        raise ValueError
    if keys[0] in (-1, REFERENCE_PREFIX):
        text = "".join(map(chr, keys[1:]))
        text.encode("utf-8")
        if keys[0] == -1 and not text:
            raise ValueError
    elif any(not 1 <= k <= 255 for k in keys):
        raise ValueError
    for field in ("enabled", "muted", "favorite", "sequence_override"):
        if type(payload[field]) is not bool:
            raise ValueError
    if payload["sequence_override"] and not long_sequence(keys):
        raise ValueError
    if type(payload["priority"]) is not int or not 1 <= payload["priority"] <= 10:
        raise ValueError
    if type(payload["uses"]) is not int or not 0 <= payload["uses"] < 2**63:
        raise ValueError
    _text(payload["action"])
    _text(payload["category"])
    if version >= 2:
        history = _usage_history(raw_history, payload["uses"], allow_reset=version >= 4)
    else:
        history = []
    if version >= 3:
        trials = _practice_trials([] if raw_trials is None else raw_trials)
    else:
        trials = []
    if version >= 4:
        resets = _usage_resets([] if raw_resets is None else raw_resets)
    else:
        resets = []
    shortcut = Shortcut(uuid.uuid4().hex, app_id, **dict(payload, keys=tuple(keys))).classified()
    return shortcut, history, trials, resets


def _marker(document):
    if MARKER_V4 in document:
        return MARKER_V4, 4
    if MARKER_V3 in document:
        return MARKER_V3, 3
    if MARKER in document:
        return MARKER, 2
    if MARKER_V1 in document:
        return MARKER_V1, 1
    return None, None


def _uses_legacy_h2_headings(visible):
    """Older exports named each application with a level-2 heading."""
    return any(token.type == "heading_open" and token.tag == "h2"
               for token in MarkdownIt("commonmark").parse(visible))


def parse_backup(document):
    """Return app/shortcut pairs or None for an ordinary Markdown document.

    Never fall back to a single destination for a broken multi-app file.
    Validate all entries before the user can confirm an import.
    """
    document = document.strip()
    if document.partition("\n")[0] != TITLE and "<!-- Click Less backup" not in document:
        return None
    marker, version = _marker(document)
    if not document.startswith(TITLE + "\n") or marker is None or not document.endswith(END):
        raise ValueError("Incomplete or unsupported Click Less backup.")
    if _uses_legacy_h2_headings(document.split(marker, 1)[0]):
        raise ValueError("This Click Less backup uses outdated ## application headings.")
    try:
        records = json.loads(document.split(marker, 1)[1][:-len(END)])
        if not isinstance(records, list) or not records:
            raise ValueError
        result = {}
        for record in records:
            app_id = _text(record["id"])
            if app_id in result or not isinstance(record["aliases"], list):
                raise ValueError
            if app_id == SYSTEM:
                app = Application(SYSTEM, "System Wide")
            else:
                executable = "" if record["executable"] == "" else _path(record["executable"])
                app = Application(app_id, _text(record["name"]), executable, executable,
                                  tuple(map(_path, record["aliases"])))
            rows = record["shortcuts"]
            if not isinstance(rows, list) or not rows:
                raise ValueError
            result[app_id] = (app, [_shortcut(app_id, row, version) for row in rows])
        return result
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError) as error:
        raise ValueError("Invalid Click Less backup data. Choose an intact export.") from error
