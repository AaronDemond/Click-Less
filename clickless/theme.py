"""Color schemes shared by Qt's palette, application stylesheet and painters."""
from string import Template

from PySide6.QtCore import QObject, QEvent, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QWidget


SCHEMES = {
    "classic": "Classic",
    "light": "Light",
    "github": "GitHub Dark",
}

# One row per visual purpose. Strict transposition requires every scheme to
# supply every role, including foregrounds on selections and solid buttons.
#                        Classic    Light      GitHub Dark
_ROLES = {
    "window":           ("#0c1013", "#f6f8fc", "#0d1117"),
    "window_mid":       ("#090d10", "#f1f5fb", "#0d1117"),
    "window_end":       ("#0e1317", "#f8faff", "#0d1117"),
    "surface":          ("#101619", "#ffffff", "#0d1117"),
    "panel":            ("#101518", "#ffffff", "#161b22"),
    "panel_mid":        ("#0b0f12", "#f8fafd", "#161b22"),
    "raised":           ("#171d21", "#ffffff", "#161b22"),
    "field_top":        ("#1d2226", "#ffffff", "#0d1117"),
    "field":            ("#15191c", "#f6f8fc", "#0d1117"),
    "button_top":       ("#242a2e", "#ffffff", "#21262d"),
    "button":           ("#191e22", "#edf2fa", "#21262d"),
    "group_top":        ("#1b2125", "#edf3fc", "#161b22"),
    "group":            ("#12171b", "#e5ecf7", "#161b22"),
    "border":           ("#697078", "#8292aa", "#6e7681"),
    "divider":          ("#41494e", "#c3cedd", "#30363d"),
    "row_line":         ("#272e33", "#dee5ef", "#21262d"),
    "scroll_thumb":     ("#4b5258", "#8394ad", "#484f58"),
    "text":             ("#f4f4f5", "#172338", "#e6edf3"),
    "muted":            ("#aab5c4", "#465974", "#9da7b3"),
    "disabled":         ("#858f99", "#617087", "#848d97"),
    "accent":           ("#ff9100", "#1555bb", "#58a6ff"),
    "chart_train":      ("#5eead4", "#00746c", "#5eead4"),
    "emphasis":         ("#ffb454", "#124fae", "#79c0ff"),
    "error":            ("#ffb454", "#ac241c", "#ff7b72"),
    "primary":          ("#ff9100", "#1758c1", "#238636"),
    "primary_hover":    ("#e58200", "#12489f", "#287f3c"),
    "primary_border":   ("#ffaa20", "#104fac", "#3fb950"),
    "on_primary":       ("#070a0c", "#ffffff", "#ffffff"),
    "hover":            ("#332414", "#e3edff", "#30363d"),
    "pressed":          ("#472a0a", "#cbdfff", "#383f49"),
    "selection":        ("#293946", "#cfe2ff", "#193961"),
    "menu_selection":   ("#70400f", "#d2e4ff", "#1f4070"),
    "help_title":       ("#5eead4", "#00746c", "#5eead4"),
    "help_heading":     ("#90c5ff", "#1957a8", "#90c5ff"),
    "help_tip":         ("#163929", "#dcfce7", "#163929"),
    "row_hover":        ("#1b252d", "#edf4ff", "#1c2128"),
    "add_edge":         ("#984400", "#e7f1ff", "#172d49"),
    "add_mid":          ("#6d2b00", "#d8e8ff", "#13233a"),
    "add_border":       ("#ffad00", "#4279cc", "#388bfd"),
    "key_top":          ("#30363a", "#ffffff", "#30363d"),
    "key":              ("#1c2125", "#f0f4fa", "#21262d"),
    "key_bottom":       ("#101416", "#dce5f3", "#161b22"),
    "key_border":       ("#777f85", "#75849c", "#6e7681"),
    "white": ("#ffffff",)*len(SCHEMES),
    "black": ("#000000",)*len(SCHEMES),
    "favorite": ("#ffbf33","#e9a200","#ffbf33"),
    "passive": ("#00863d",)*len(SCHEMES),
    "passive_hover": ("#006d35",)*len(SCHEMES),
    "danger": ("#991b21",)*len(SCHEMES),
    "danger_hover": ("#bb2329",)*len(SCHEMES),
    "focus":            ("#006bff", "#093b8e", "#58a6ff"),
    "dialog_focus":     ("#3fb950", "#000000", "#58a6ff"),
    "icon_highlight":   ("#3fb950", "#1555bb", "#3fb950"),
    "blue_button_focus": ("#000000", "#000000", "#ffffff"),
    "dialog_checked_border": ("#0c1013", "#104fac", "#0d1117"),
    "warning_fill":     ("#3d3414", "#fff4c2", "#3d3414"),
    "warning_hover":    ("#524616", "#ffe89a", "#524616"),
    "warning_border":   ("#c9a227", "#d4a017", "#d4a017"),
    "warning_text":     ("#ffe08a", "#6a4b00", "#ffe08a"),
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
    palette["dialog_focus"] = PALETTES["light"]["dialog_focus"]
    palette["blue_button_focus"] = palette["dialog_focus"]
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
    if _ink(palette["surface"]) != _ink(PALETTES[base]["surface"]):
        contrast = PALETTES["light" if _ink(palette["surface"]) != "#ffffff" else "github"]
        for role in ("help_title", "help_heading", "help_tip", "chart_train"):
            palette[role] = contrast[role]
    if palette["primary"] != PALETTES[base]["primary"]:
        palette["on_primary"] = _ink(palette["primary"])
    palette["dialog_checked_border"] = palette["primary_border"]
    return palette


def _ink(background):
    return "#101418" if QColor(background).lightnessF() > 0.55 else "#ffffff"


def stylesheet(template, palette):
    # Classic uses amber for errors. Keep the reference warning red on every background.
    warning_scheme = "github" if _ink(palette["raised"]) == "#ffffff" else "light"
    # Qt stylesheet SVG images do not inherit the widget foreground.
    return Template(template).substitute(
        palette,
        reference_red=PALETTES[warning_scheme]["error"],
        arrow_suffix="-dark" if _ink(palette["field"]) != "#ffffff" else "",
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

    def __init__(self, app, template, scheme_styles=None):
        super().__init__(app)
        self.app = app
        self.template = template
        self.scheme_styles = scheme_styles or {}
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
        self.app.setStyleSheet(stylesheet(self.template + self.scheme_styles.get(scheme, ""), _active))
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
