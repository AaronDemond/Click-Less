"""Color schemes shared by Qt's palette, application stylesheet and painters."""
from string import Template

from PySide6.QtCore import QObject, QEvent, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QWidget


SCHEMES = {
    "classic": "Classic",
    "light": "Light",
    "forest": "Midnight Forest",
    "amethyst": "Amethyst",
    "github": "GitHub Dark",
}

# One row per visual purpose. Strict transposition requires every scheme to
# supply every role, including foregrounds on selections and solid buttons.
#                        Classic    Light      Forest     Amethyst   GitHub Dark
_ROLES = {
    "window":           ("#0c1013", "#f6f8fc", "#040907", "#100e19", "#0d1117"),
    "window_mid":       ("#090d10", "#f1f5fb", "#020604", "#0e0c17", "#0d1117"),
    "window_end":       ("#0e1317", "#f8faff", "#060d0a", "#141020", "#0d1117"),
    "surface":          ("#101619", "#ffffff", "#091510", "#191528", "#0d1117"),
    "panel":            ("#101518", "#ffffff", "#0a1711", "#1b1629", "#161b22"),
    "panel_mid":        ("#0b0f12", "#f8fafd", "#06110c", "#161223", "#161b22"),
    "raised":           ("#171d21", "#ffffff", "#0e2118", "#251f37", "#161b22"),
    "field_top":        ("#1d2226", "#ffffff", "#10251b", "#2b2341", "#0d1117"),
    "field":            ("#15191c", "#f6f8fc", "#0a1912", "#221b34", "#0d1117"),
    "button_top":       ("#242a2e", "#ffffff", "#173025", "#34294c", "#21262d"),
    "button":           ("#191e22", "#edf2fa", "#102219", "#29203d", "#21262d"),
    "group_top":        ("#1b2125", "#edf3fc", "#10271b", "#2d2344", "#161b22"),
    "group":            ("#12171b", "#e5ecf7", "#0d1b14", "#231c35", "#161b22"),
    "border":           ("#697078", "#8292aa", "#537963", "#816da1", "#6e7681"),
    "divider":          ("#41494e", "#c3cedd", "#274535", "#493960", "#30363d"),
    "row_line":         ("#272e33", "#dee5ef", "#183225", "#332944", "#21262d"),
    "scroll_thumb":     ("#4b5258", "#8394ad", "#426c55", "#69548b", "#484f58"),
    "text":             ("#f4f4f5", "#172338", "#e2f9eb", "#f5f0ff", "#e6edf3"),
    "muted":            ("#aab5c4", "#465974", "#98bfa8", "#bfafd9", "#9da7b3"),
    "disabled":         ("#858f99", "#617087", "#779784", "#9c8cb6", "#848d97"),
    "accent":           ("#ff9100", "#1555bb", "#40e891", "#c19bff", "#58a6ff"),
    "emphasis":         ("#ffb454", "#124fae", "#64eda4", "#d1b5ff", "#79c0ff"),
    "error":            ("#ffb454", "#ac241c", "#ff9985", "#ff9fbc", "#ff7b72"),
    "primary":          ("#ff9100", "#1758c1", "#36d685", "#b78aff", "#238636"),
    "primary_hover":    ("#ffab2f", "#12489f", "#5de69e", "#c9a7ff", "#287f3c"),
    "primary_border":   ("#ffaa20", "#104fac", "#69f4ad", "#d1b1ff", "#3fb950"),
    "on_primary":       ("#070a0c", "#ffffff", "#02170d", "#1b0c33", "#ffffff"),
    "hover":            ("#332414", "#e3edff", "#133a25", "#3d2c59", "#30363d"),
    "pressed":          ("#472a0a", "#cbdfff", "#18482e", "#49346e", "#383f49"),
    "selection":        ("#293946", "#cfe2ff", "#15442c", "#483566", "#193961"),
    "menu_selection":   ("#70400f", "#d2e4ff", "#145036", "#4b366b", "#1f4070"),
    "row_hover":        ("#1b252d", "#edf4ff", "#112e20", "#302548", "#1c2128"),
    "add_edge":         ("#984400", "#e7f1ff", "#10442d", "#422766", "#172d49"),
    "add_mid":          ("#6d2b00", "#d8e8ff", "#0c3522", "#34214d", "#13233a"),
    "add_border":       ("#ffad00", "#4279cc", "#35c77e", "#a77dea", "#388bfd"),
    "key_top":          ("#30363a", "#ffffff", "#1d3f2e", "#42325e", "#30363d"),
    "key":              ("#1c2125", "#f0f4fa", "#10291d", "#2e2443", "#21262d"),
    "key_bottom":       ("#101416", "#dce5f3", "#091b12", "#211a33", "#161b22"),
    "key_border":       ("#777f85", "#75849c", "#57876d", "#927ab3", "#6e7681"),
    "white": ("#ffffff",)*5,
    "favorite": ("#ffbf33","#e9a200","#ffbf33","#ffbf33","#ffbf33"),
    "passive": ("#00863d",)*5,
    "passive_hover": ("#006d35",)*5,
    "focus":            ("#006bff", "#093b8e", "#7bffc1", "#e3c8ff", "#58a6ff"),
}

PALETTES = {
    name: dict(zip(_ROLES, column, strict=True))
    for name, column in zip(SCHEMES, zip(*_ROLES.values(), strict=True), strict=True)
}
_CUSTOM = {"Background": "surface", "Text": "text", "Accent": "accent", "Borders": "border"}


def editable_colors(scheme):
    return {label: PALETTES[scheme][role] for label, role in _CUSTOM.items()}


DEFAULTS = editable_colors("classic")
_active = PALETTES["classic"]


def color(role):
    """Resolve at paint time so existing widgets follow live previews."""
    return QColor(_active[role])


def custom_colors(values):
    """Accept legacy four-color settings and ignore invalid metadata."""
    colors = {k: QColor(v).name() for k, v in values.items()
              if k in _CUSTOM and isinstance(v, str) and QColor(v).isValid()}
    base = values.get("base")
    if colors and isinstance(base, str) and base in SCHEMES:
        colors["base"] = base
    return colors


def selected_scheme(saved, custom):
    if saved is None:
        return "custom" if custom and {**DEFAULTS, **custom} != DEFAULTS else "classic"
    if saved in SCHEMES or (saved == "custom" and custom):
        return saved
    return "classic"


def _custom_palette(values):
    base = values.get("base", "classic")
    if not isinstance(base, str) or base not in SCHEMES:
        base = "classic"
    palette = PALETTES[base].copy()
    defaults = editable_colors(base)
    overrides = custom_colors(values)
    groups = {
        "Background": ("window", "window_mid", "window_end", "surface", "panel", "panel_mid",
                       "raised", "field_top", "field", "button_top", "button", "group_top",
                       "group", "key_top", "key", "key_bottom"),
        "Text": ("text", "muted"),
        "Accent": ("accent", "emphasis", "primary", "primary_hover", "primary_border", "add_border", "focus"),
        "Borders": ("border", "key_border", "divider", "row_line", "scroll_thumb"),
    }
    for label, value in overrides.items():
        if label in groups and value != defaults[label]:
            for role in groups[label]:
                palette[role] = value
    if palette["primary"] != PALETTES[base]["primary"]:
        palette["on_primary"] = _ink(palette["primary"])
    return palette


def _ink(background):
    return "#101418" if QColor(background).lightnessF() > 0.55 else "#ffffff"


def stylesheet(template, palette):
    # Qt stylesheet SVG images do not inherit the widget foreground.
    return Template(template).substitute(
        palette, arrow_suffix="-dark" if _ink(palette["field"]) != "#ffffff" else "",
        check_suffix="-light" if _ink(palette["on_primary"]) != "#ffffff" else "")


_PALETTE_ROLES = {
    QPalette.Window: "window", QPalette.Base: "surface", QPalette.AlternateBase: "raised",
    QPalette.Button: "button", QPalette.ToolTipBase: "raised", QPalette.ToolTipText: "text",
    QPalette.WindowText: "text", QPalette.Text: "text", QPalette.ButtonText: "text",
    QPalette.PlaceholderText: "muted", QPalette.Link: "accent", QPalette.LinkVisited: "emphasis",
    QPalette.Highlight: "selection", QPalette.HighlightedText: "text", QPalette.BrightText: "error",
    QPalette.Light: "button_top", QPalette.Mid: "border", QPalette.Dark: "divider",
    QPalette.Midlight: "raised", QPalette.Shadow: "window_mid", QPalette.Accent: "accent",
}


def large_mode():
    theme = getattr(QApplication.instance(), "shortcut_theme", None)
    return bool(theme and theme.large_mode)


class Theme(QObject):
    changed = Signal()

    def __init__(self, app, template):
        super().__init__(app)
        self.app = app
        self.template = template
        self.large_mode = False
        # Only legacy custom styles need literal substitution. Keep the normal
        # widget event path free of application-wide Python callbacks.
        self.scheme = None

    def apply(self, scheme, custom=None):
        global _active
        # Older callers pass the four custom colors directly.
        if isinstance(scheme, dict):
            scheme, custom = "custom", scheme
        if scheme == "custom" and self.scheme != "custom":
            self.app.installEventFilter(self)
        leaving_custom = self.scheme == "custom" and scheme != "custom"
        self.scheme = scheme
        _active = _custom_palette(custom or {}) if scheme == "custom" else PALETTES[scheme]
        palette = QPalette()
        for role, key in _PALETTE_ROLES.items():
            palette.setColor(role, color(key))
        for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
            palette.setColor(QPalette.Disabled, role, color("disabled"))
        self.app.setPalette(palette)
        self.app.setStyleSheet(stylesheet(self.template, _active))
        if leaving_custom:
            self.app.removeEventFilter(self)
        self.changed.emit()

    def eventFilter(self, widget, event):
        # Compatibility for old local styles using the four customizable literals.
        if event.type() in (QEvent.Polish, QEvent.StyleChange) and isinstance(widget, QWidget):
            current = widget.styleSheet()
            if current:
                source = widget.property("_legacy_source")
                if current != widget.property("_legacy_output"):
                    if not any(value in current for value in DEFAULTS.values()):
                        return False
                    source = current
                    widget.setProperty("_legacy_source", source)
                output = source
                for label, literal in DEFAULTS.items():
                    output = output.replace(literal, _active[_CUSTOM[label]])
                widget.setProperty("_legacy_output", output)
                if output != current:
                    widget.setStyleSheet(output)
        return False
