"""Starter shortcut packs bundled with the application."""
from pathlib import Path

from .markdown_import import read_rows
from .storage import SYSTEM

STARTER_DIR = Path(__file__).with_name("assets") / "starting-shortcuts"

# Each pack is identified by the discovered program file, then shown under the
# catalog name Click Less already has for that application.
PACKS = (
    {"key": "discord", "files": ("Discord.md",), "executables": ("discord.exe",)},
    {"key": "file-explorer", "files": ("File-Explorer.md",), "executables": ("explorer.exe",)},
    {"key": "firefox", "files": ("Firefox.md",), "executables": ("firefox.exe",)},
    {"key": "chrome", "files": ("Google-Chrome.md",), "executables": ("chrome.exe",)},
    {"key": "edge", "files": ("Microsoft-Edge.md",), "executables": ("msedge.exe",)},
    {"key": "excel", "files": ("Microsoft-Excel.md",), "executables": ("excel.exe",)},
    {"key": "word", "files": ("Microsoft-Word.md",), "executables": ("winword.exe",)},
    {"key": "outlook", "files": ("Outlook-New.md",), "executables": ("olk.exe",)},
    {"key": "powerpoint", "files": ("PowerPoint.md",), "executables": ("powerpnt.exe",)},
    {"key": "slack", "files": ("Slack.md",), "executables": ("slack.exe",)},
    {"key": "spotify", "files": ("Spotify.md",), "executables": ("spotify.exe",)},
    {
        "key": "system-wide",
        "files": ("Windows-11.md", "System-wide-shortcuts.md"),
        "system": True,
        "label": "System-wide",
    },
    {"key": "teams", "files": ("Teams.md",), "executables": ("ms-teams.exe", "teams.exe")},
    {"key": "terminal", "files": ("Terminal.md",), "executables": ("windowsterminal.exe",)},
    {"key": "vscode", "files": ("VS-Code.md",), "executables": ("code.exe",)},
)


def executable_names(app):
    names = set()
    for path in (app.executable, *app.aliases):
        if path:
            names.add(Path(path).name.casefold())
    return names


def candidate_rank(app):
    stem = Path(app.executable).stem.casefold() if app.executable else ""
    named = 0 if app.name.casefold() == stem else 1
    return (1 if app.executable else 0, named, app.name.casefold())


def match_pack(pack, applications):
    apps = list(applications)
    if pack.get("system"):
        return next((app for app in apps if app.id == SYSTEM), None)
    wanted = {name.casefold() for name in pack["executables"]}
    matches = [
        app for app in apps
        if app.id != SYSTEM and executable_names(app) & wanted
    ]
    if not matches:
        return None
    return max(matches, key=candidate_rank)


def available_packs(applications):
    """Return chooser rows for System-wide and every discovered starter app."""
    choices = []
    for pack in PACKS:
        app = match_pack(pack, applications)
        if app is None:
            continue
        choices.append({
            "key": pack["key"],
            "label": pack.get("label") or app.name,
            "app": app,
            "files": pack["files"],
        })
    system = [choice for choice in choices if choice["key"] == "system-wide"]
    others = sorted(
        (choice for choice in choices if choice["key"] != "system-wide"),
        key=lambda choice: choice["label"].casefold(),
    )
    return system + others


def load_pack_rows(choice):
    rows = []
    for filename in choice["files"]:
        path = STARTER_DIR / filename
        document = path.read_text(encoding="utf-8-sig")
        rows.extend(read_rows(document))
    return rows
