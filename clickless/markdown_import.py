"""Read Markdown tables as data. Never render HTML or follow links."""
from dataclasses import dataclass
import re
import uuid

from markdown_it import MarkdownIt

from .storage import (REFERENCE_CATEGORY, REFERENCE_PREFIX, Shortcut, canonical_keys,
                      is_reference_category, long_sequence)
from .windows import KEY_NAMES, MODIFIERS


TYPES = ("Key combination", "Typed sequence", "Individual key")
HEADERS = ("shortcut", "action", "category")
NAMES = {label.casefold(): vk for vk, label in KEY_NAMES.items()}
NAMES.update({"control": 17, "windows": 91, "escape": 27, "return": 13,
              "page up": 33, "page down": 34, "del": 46, "ins": 45})
for direction in ("left", "up", "right", "down"):
    NAMES[direction + " arrow"] = NAMES["arrow " + direction] = NAMES[direction]
for symbol in "0123456789*+-./":
    for prefix in ("num pad", "numpad"):
        NAMES[prefix + " " + symbol] = NAMES[prefix + symbol] = NAMES["num " + symbol]


def mode_for(keys):
    if keys[0] == REFERENCE_PREFIX:
        return 1
    if keys[0] == -1:
        return 2 if len(keys) == 2 else 1
    return 2 if len(keys) == 1 else 0


def parse_keys(text):
    text = text.strip()
    if not text or not text.isprintable():
        raise ValueError("Enter a printable shortcut")
    if len(text) == 1:
        return (-1, ord(text))
    name = " ".join(text.casefold().split())
    if name in NAMES:
        return (NAMES[name],)
    if "+" in text:
        mods = set()
        rest = name
        while "+" in rest and rest != "+" and rest not in NAMES:
            part, rest = (s.strip() for s in rest.split("+", 1))
            vk = NAMES.get(part)
            if vk not in MODIFIERS or vk in mods:
                raise ValueError("Expected distinct Ctrl, Shift, Alt or Win modifiers")
            mods.add(vk)
        if rest == "+":
            mods.add(16)
            rest = "="
        key = NAMES.get(rest)
        if not key or key in MODIFIERS:
            raise ValueError("Missing or unknown final key")
        return tuple(sorted(mods | {key}))
    if re.search(r"\b(ctrl|control|shift|alt|win|windows)\b", name):
        raise ValueError("Separate modifiers with +")
    if len(text) > 32:
        raise ValueError("Sequence exceeds 32 characters")
    return (-1, *map(ord, text))


def read_rows(markdown):
    in_table = False
    for token in MarkdownIt("commonmark").enable("table").parse(markdown):
        if token.type == "table_open":
            in_table = True
            columns = None
        elif token.type == "tr_open":
            cells = []
            line = token.map[0] + 1
        elif token.type == "inline" and in_table:
            cells.append("".join(child.content for child in token.children
                                 if child.type in ("text", "code_inline")).strip())
        elif token.type == "tr_close":
            if columns is None:
                names = [cell.casefold() for cell in cells]
                columns = ([names.index(h) for h in HEADERS]
                           if all(names.count(h) == 1 for h in HEADERS) else [])
            elif columns:
                yield (line, *(cells[i] for i in columns))
        elif token.type == "table_close":
            in_table = False


@dataclass
class PreviewRow:
    line: int
    text: str
    action: str
    category: str
    status: str
    shortcut: Shortcut | None = None


def preview(rows, app_id, existing, categories):
    seen_keys = set()
    seen_actions = set()
    for s in existing:
        if s.app_id == app_id and not s.reference_only:
            seen_keys.add(canonical_keys(s.keys))
            seen_actions.add(s.action.strip())
    names = {c.casefold(): c for c in categories}
    for line, text, action, category in rows:
        action = action.strip()
        row = PreviewRow(line, text, action, category, "")
        try:
            keys = parse_keys(text)
            if not action or not category:
                raise ValueError("Missing action or category")
            if is_reference_category(category):
                raise ValueError("Reference category")
            if long_sequence(keys):
                row.category = REFERENCE_CATEGORY
                row.status = "Reference · More than 3 characters"
            else:
                row.status = "Ready"
        except ValueError as error:
            keys = (REFERENCE_PREFIX, *map(ord, text))
            action = action or text or "Unspecified action"
            row.category = REFERENCE_CATEGORY
            row.status = f"Reference · {error}"
        combination = canonical_keys(keys)
        classified = Shortcut(uuid.uuid4().hex, app_id, keys, action, row.category).classified()
        if classified.reference_only:
            row.category = REFERENCE_CATEGORY
            row.shortcut = classified
        elif combination in seen_keys or action in seen_actions:
            row.status = "Duplicate"
        else:
            seen_keys.add(combination)
            seen_actions.add(action)
            row.category = names.setdefault(category.casefold(), category)
            row.shortcut = Shortcut(uuid.uuid4().hex, app_id, keys, action, row.category).classified()
        yield row
