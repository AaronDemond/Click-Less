from __future__ import annotations
from PySide6.QtCore import Qt, QEvent, QPoint, QRectF, QSize, Signal, QSignalBlocker, QObject
from PySide6.QtGui import (QColor, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap, QLinearGradient,
                         QFont, QFontMetrics)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication, QWidget, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QToolTip,
                              QStyledItemDelegate, QStyleOptionViewItem, QStyleOptionComboBox, QStyle, QFrame, QComboBox, QCheckBox)
from .windows import key_labels
from .theme import PALETTES, color, stylesheet, large_mode

PATHS = {
    "help": '<circle cx="14" cy="14" r="11.5"/><path d="M10.4 10a3.7 3.7 0 1 1 5.6 3.2c-1.6 1-2 1.6-2 3.1M14 20v.25"/>',
    "score": '<path d="M5.4 15.6c1.8 1.3 3.5 3.8 4.8 6.1 3.4-6.8 7.8-12.2 13.2-16.1"/>',
    "settings": ('<circle cx="14" cy="14" r="4.2"/>'
                 '<path d="M12 2h4l.7 3 2.1.9 2.6-1.6 2.8 2.8-1.6 2.6.9 2.1 2.5.6v3.2l-2.5.6-.9 2.1 1.6 2.6-2.8 2.8-2.6-1.6-2.1.9-.7 3h-4l-.7-3-2.1-.9-2.6 1.6-2.8-2.8 1.6-2.6-.9-2.1-2.5-.6v-3.2l2.5-.6.9-2.1-1.6-2.6 2.8-2.8 2.6 1.6 2.1-.9Z"/>'),
    "play": '<path fill="currentColor" d="M6 3v22l18-11Z"/>',
    "import": '<path d="M14 2v17m-6-6 6 6 6-6M3 15v10h22V15"/>',
    "export": '<path d="M14 19V2m-6 6 6-6 6 6M3 13v12h22V13"/>',
    "monitor": '<rect x="3" y="4" width="22" height="15" rx="1"/><path d="M10 24h8M14 19v5"/>',
    "chart": '<path d="M4 4v20h21M8 17l5-6 4 3 7-9"/>',
    "pencil": '<path d="m5 19-1 5 5-1L24 8l-4-4L5 19Zm12-12 4 4M5 19l4 4"/>',
    "trash": '<path d="M5 7h18M11 7V3h6v4M8 7l1 18h10l1-18M12 11v10M16 11v10"/>',
    "plus": '<path d="M14 4v20M4 14h20"/>',
    "search": '<circle cx="11" cy="11" r="8"/><path d="m17 17 8 8"/>',
    "down": '<path d="m6 10 8 8 8-8"/>',
    "right": '<path d="m10 6 8 8-8 8"/>',
    "close": '<path d="m6 6 16 16M22 6 6 22"/>',
    "min": '<path d="M5 14h18"/>',
    "max": '<rect x="6" y="6" width="16" height="16" rx="2"/>',
    "resize": '<path d="M5 23 23 5M15 23l8-8"/>',
    "info": '<circle cx="14" cy="14" r="11"/><path d="M14 12v8M14 7v1"/>',
    "caution": '<path d="M14 3.5 25.5 24H2.5Z"/><path d="M14 11v6.5M14 21v.2"/>',
    "bolt": '<path fill="currentColor" stroke="none" d="M13 1 4 16h8l-3 11L25 11h-9L22 1Z"/>',
    "check": '<path d="m5 14 6 6L24 6"/>',
    "muted": '<path d="M3 11h5l6-5v16l-6-5H3ZM19 10l7 8M26 10l-7 8"/>',
}

def icon(name, role="text", size=28):
    ink = color(role).name()
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 28 28" fill="none" color="{ink}" stroke="{ink}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{PATHS[name]}</svg>'
    pix = QPixmap(size*2,size*2)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    pix.setDevicePixelRatio(2)
    artwork = QIcon(pix)
    if name == "search" and classic_theme():
        artwork.addPixmap(pix, QIcon.Active)
    return artwork


class ThemedIcon(QObject):
    """Re-render cached button and label artwork when the palette changes."""

    def __init__(self, widget, name, role, size):
        super().__init__(widget)
        self.name, self.role, self.size = name, role, size
        theme = getattr(QApplication.instance(), "shortcut_theme", None)
        if theme:
            theme.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        artwork = icon(self.name, self.role, self.size)
        widget = self.parent()
        if isinstance(widget, QLabel):
            widget.setPixmap(artwork.pixmap(self.size, self.size))
        else:
            widget.setIcon(artwork)


def set_icon(widget, name, role="text", size=28):
    if hasattr(widget, "themed_icon"):
        widget.themed_icon.name = name
        widget.themed_icon.role = role
        widget.themed_icon.size = size
        widget.themed_icon.refresh()
    else:
        widget.themed_icon = ThemedIcon(widget, name, role, size)


ICON_HIGHLIGHT_SCALE = 1.10


def classic_theme():
    theme = getattr(QApplication.instance(), "shortcut_theme", None)
    return theme is not None and theme.scheme == "classic"


def uses_icon_highlight(widget):
    theme = getattr(QApplication.instance(), "shortcut_theme", None)
    return widget.isEnabled() and theme is not None and theme.scheme in PALETTES


def icon_highlighted(widget):
    # Qt can focus a row editor under the pointer only in an active window.
    return widget.underMouse() or (widget.hasFocus() and not classic_theme())


class DropdownComboBox(QComboBox):
    """Fit the list border to the field without Qt's outer menu padding."""

    align_to_field = True

    def showPopup(self):
        if not self.count():
            return
        if not self.align_to_field:
            return super().showPopup()
        view = self.view()
        popup = view.window()
        popup.ensurePolished()
        view.ensurePolished()
        view.setMouseTracking(True)
        view.viewport().setAttribute(Qt.WA_Hover)
        popup.setContentsMargins(0, 0, 0, 0)
        layout = popup.layout()
        layout.setContentsMargins(0, 0, 0, 0)
        # Qt can create menu spacers before the field's dropdown style is applied.
        # They sit outside the list, so changing the list's padding cannot remove them.
        for index in (0, layout.count() - 1):
            spacer = layout.itemAt(index).spacerItem()
            if spacer is not None:
                spacer.changeSize(0, 0, QSizePolicy.Fixed, QSizePolicy.Fixed)
        layout.invalidate()
        # Show complete rows, using a scrollbar only when the list cannot fit.
        top = self.mapToGlobal(QPoint(0, 0))
        bottom = top.y() + self.height()
        screen = self.screen().availableGeometry()
        space = max(top.y() - screen.top(), screen.bottom() + 1 - bottom)
        margins = view.contentsMargins()
        row_height = max(1, view.sizeHintForRow(0))
        capacity = max(1, (space - margins.top() - margins.bottom()) // row_height)
        self.setMaxVisibleItems(min(self.count(), capacity))
        super().showPopup()
        # Keep Qt's above-field placement when there isn't room below.
        y = bottom if popup.y() >= top.y() else top.y() - popup.height()
        popup.setGeometry(top.x(), y, self.width(), popup.height())


class FullListComboBox(DropdownComboBox):
    """Show a short, fixed set of choices without scrolling or clipping the last row."""

    bottom_padding = 0

    def __init__(self):
        super().__init__()
        view = self.view()
        view.setFrameShape(QFrame.NoFrame)
        view.setSpacing(0)
        view.setContentsMargins(0, 0, 0, 0)
        view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    def showPopup(self):
        if not self.count():
            return
        view = self.view()
        # Size the list before Qt scrolls to the current choice. The last row's
        # viewport position can be offset when Reference is already selected.
        view.ensurePolished()
        content = sum(view.sizeHintForRow(row) for row in range(self.count()))
        margins = view.contentsMargins()
        view.setFixedHeight(content + margins.top() + margins.bottom() + self.bottom_padding)
        super().showPopup()
        popup = view.window()
        # The active style can add row padding when the popup becomes visible.
        view.doItemsLayout()
        first = view.visualRect(view.model().index(0, 0))
        last = view.visualRect(view.model().index(self.count() - 1, 0))
        if first.isValid() and last.isValid():
            required = last.bottom() - first.top() + 1 + self.bottom_padding
            adjustment = required - view.viewport().height()
            if adjustment:
                view.setFixedHeight(view.height() + adjustment)
        # Include the popup's own frame and layout margins outside the list.
        popup.layout().activate()
        popup.setFixedHeight(popup.layout().totalSizeHint().height())
        view.scrollToTop()
        # The separate popup window also needs the list background around its rows.
        fill = QColor(color("raised"))
        palette = popup.palette()
        palette.setColor(QPalette.Window, fill)
        palette.setColor(QPalette.Base, fill)
        popup.setPalette(palette)
        popup.setAutoFillBackground(True)


class PriorityPicker(FullListComboBox):
    # Table cells have their own inset around the picker.
    align_to_field = False
    bottom_padding = 4

    def __init__(self, shortcut):
        super().__init__()
        self.setAccessibleName(f"Priority for {shortcut.action}")
        self.setToolTip("Higher priorities appear more often in automatic practice and Train. 10 is highest.")
        self.addItems([str(value) for value in range(1, 11)])
        self.setCurrentText(str(shortcut.priority))
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMaxVisibleItems(10)
        self._mouse_selection = False
        self.view().viewport().installEventFilter(self)
        self.activated.connect(self._release_mouse_focus)

    def paintEvent(self, event):
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        arrow = self.style().subControlRect(QStyle.CC_ComboBox, option, QStyle.SC_ComboBoxArrow, self)
        draw_arrow = uses_icon_highlight(self)
        highlighted = draw_arrow and icon_highlighted(self)
        if classic_theme():
            option.state &= ~QStyle.State_HasFocus
        ink = color("icon_highlight") if highlighted else option.palette.buttonText().color()
        with QPainter(self) as painter:
            # Keep the native frame and popup, but position the value beside the arrow.
            self.style().drawComplexControl(QStyle.CC_ComboBox, option, painter, self)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.translate(arrow.center())
            width = painter.fontMetrics().horizontalAdvance(option.currentText)
            if highlighted:
                # Scale the pair around its midpoint without resizing the editor.
                center = -(width + 5) / 2
                painter.translate(center, 0)
                painter.scale(ICON_HIGHLIGHT_SCALE, ICON_HIGHLIGHT_SCALE)
                painter.translate(-center, 0)
            painter.setPen(ink)
            label = QRectF(-self.width(), -self.height() / 2, self.width() - 11, self.height())
            painter.drawText(label, Qt.AlignRight | Qt.AlignVCenter, option.currentText)
            if not draw_arrow:
                return
            painter.setPen(QPen(ink, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            path = QPainterPath()
            path.moveTo(-6, -3)
            path.lineTo(0, 3)
            path.lineTo(6, -3)
            painter.drawPath(path)

    def eventFilter(self, watched, event):
        # Qt handles popup clicks on the viewport before the view emits clicked.
        if event.type() == QEvent.MouseButtonRelease:
            self._mouse_selection = event.button() == Qt.LeftButton
        return super().eventFilter(watched, event)

    def showPopup(self):
        self._mouse_selection = False
        super().showPopup()

    def _release_mouse_focus(self):
        if self._mouse_selection:
            self._mouse_selection = False
            self.clearFocus()

    def wheelEvent(self, event):
        # Scrolling the table should never change a saved priority.
        event.ignore()


class CatalogButton(QPushButton):
    """Keep the focus border for keyboard navigation and release it on mouse clicks."""

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.hasFocus():
            self.clearFocus()
        super().mousePressEvent(event)


class ActionHint(QWidget):
    """Keep the pointer and warning available when Qt disables the button."""

    def __init__(self, button):
        super().__init__()
        self.button = button
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(button.sizePolicy())
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(button)

    def set_availability(self, enabled, description, reason):
        self.button.setEnabled(enabled)
        self.button.setAttribute(Qt.WA_TransparentForMouseEvents, not enabled)
        self.button.setToolTip(description if enabled else reason)
        self.setProperty("warningTip", not enabled)
        self.setToolTip("" if enabled else reason)

    def mouseReleaseEvent(self, event):
        if (event.button() == Qt.LeftButton and not self.button.isEnabled()
                and self.rect().contains(event.position().toPoint())):
            QToolTip.showText(event.globalPosition().toPoint(), self.toolTip(), self, self.rect())
            return
        super().mouseReleaseEvent(event)


class CatalogIconButton(CatalogButton):
    """Scale and recolor the artwork without resizing the click target."""

    def leaveEvent(self, event):
        if uses_icon_highlight(self):
            self.clearFocus()
        super().leaveEvent(event)

    def paintEvent(self, event):
        if not uses_icon_highlight(self):
            return super().paintEvent(event)
        highlighted = icon_highlighted(self)
        size = self.iconSize().width()
        artwork = self.icon()
        side = size
        if highlighted:
            side *= ICON_HIGHLIGHT_SCALE
            key = (self.themed_icon.name, size, color("icon_highlight").name())
            if getattr(self, "_highlight_key", None) != key:
                self._highlight_icon = icon(self.themed_icon.name, "icon_highlight", round(side))
                self._highlight_key = key
            artwork = self._highlight_icon
        target = QRectF(0, 0, side, side)
        target.moveCenter(QRectF(self.rect()).center())
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            pixmap = artwork.pixmap(round(side * self.devicePixelRatioF()))
            painter.drawPixmap(target, pixmap, QRectF(pixmap.rect()))


def icon_button(name, tooltip, role="text", size=28, *, button_type=CatalogButton, show_tooltip=True):
    button = button_type()
    button.setObjectName("iconButton")
    set_icon(button, name, role, size)
    button.setIconSize(QSize(size,size))
    button.setFixedSize(size+14,size+14)
    if show_tooltip:
        button.setToolTip(tooltip)
    button.setAccessibleName(tooltip)
    button.setCursor(Qt.PointingHandCursor)
    return button


class ElidingLabel(QLabel):
    """Keep the full text available when the reminder is widened again."""
    def __init__(self, mode=Qt.ElideRight):
        super().__init__()
        self.mode = mode
        self.full_text = ""
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

    def set_full_text(self, text):
        self.full_text = text
        self.setText(self.fontMetrics().elidedText(text, self.mode, self.contentsRect().width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.set_full_text(self.full_text)


class KeycapLayout:
    """Measure and draw one shortcut. Finder can wrap and right-align its lines."""

    def __init__(self, keys, max_width=None):
        large = large_mode()
        self.font = QFont("Segoe UI")
        self.font.setPixelSize(15 if large else 13)
        self.font.setWeight(QFont.DemiBold)
        metrics = QFontMetrics(self.font)
        minimum, padding = (34, 18) if large else (25, 12)
        self.radius = 5 if large else 4
        sequence = bool(keys and keys[0] == -1)
        self.gap = (12 if sequence else 24) if large else (8 if sequence else 17)
        self.cap_height = 28 if large else 22
        height = self.cap_height
        self.caps = []
        self.width = 0
        x = y = 0
        for label in key_labels(keys):
            width = max(minimum, metrics.horizontalAdvance(label) + padding)
            gap = self.gap if x else 0
            if max_width is not None and x and x + gap + width > max_width:
                y += height + 6
                height = self.cap_height
                x = 0
                if sequence:
                    gap = 0
            x += gap
            if max_width is not None and x + width > max_width:
                # An expression or a long key name stays inside a single cap.
                width = max(1, max_width - x)
                bounds = metrics.boundingRect(0, 0, max(1, width - padding), 0,
                                              Qt.TextWrapAnywhere, label)
                height = max(height, bounds.height() + 6)
            self.caps.append((label, QRectF(x, y, width, height), bool(gap and not sequence)))
            x += width
            self.width = max(self.width, x)
        self.height = y + height
        self.inset = padding / 2
        if max_width is not None:
            # Align each line to the right edge of the shortcut column.
            last_y = None
            for _, rect, _ in reversed(self.caps):
                if rect.y() != last_y:
                    last_y = rect.y()
                    offset = self.width - rect.right()
                rect.translate(offset, 0)

    def paint(self, painter):
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setFont(self.font)
        for label, rect, plus in self.caps:
            gradient = QLinearGradient(0, rect.top()-1, 0, rect.bottom()+1)
            gradient.setColorAt(0, color("key_top"))
            gradient.setColorAt(.35, color("key"))
            gradient.setColorAt(1, color("key_bottom"))
            painter.setBrush(gradient)
            painter.setPen(QPen(color("key_border"), 1))
            painter.drawRoundedRect(rect, self.radius, self.radius)
            painter.setPen(color("text"))
            if plus:
                painter.drawText(QRectF(rect.left()-self.gap, rect.top(), self.gap, rect.height()),
                                 Qt.AlignCenter, "+")
            if rect.height() > self.cap_height:
                inset = min(self.inset, (rect.width() - 1) / 2)
                painter.drawText(rect.adjusted(inset, 0, -inset, 0),
                                 Qt.AlignCenter | Qt.TextWrapAnywhere, label)
            else:
                painter.drawText(rect, Qt.AlignCenter, label)


class KeyCaps(QWidget):
    clicked = Signal()
    def __init__(self, keys=(), parent=None, capture=False):
        super().__init__(parent)
        self.keys = keys
        self.capture = capture
        self.recording = False
        self.setMinimumHeight(38 if large_mode() else 30)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        if capture:
            self.setAttribute(Qt.WA_Hover)
            self.setObjectName("keyCapture")
            self.setCursor(Qt.PointingHandCursor)
            self.setFocusPolicy(Qt.StrongFocus)
            self.setAccessibleName("Record shortcut")
            self.setToolTip("Click, then press the shortcut keys together. Press Escape to cancel recording.")
    def set_keys(self, keys):
        self.keys = tuple(keys)
        self.recording = False
        self.update()
    def mousePressEvent(self,event):
        if self.capture:
            self.recording = True
            self.setFocus()
            self.update()
            self.clicked.emit()
    def keyPressEvent(self,event):
        # Recording is handled by the native observer, including Windows shortcuts.
        if self.capture and self.recording:
            event.accept()
        else:
            super().keyPressEvent(event)
    def focusInEvent(self,event):
        super().focusInEvent(event)
        if self.capture and event.reason() in (Qt.TabFocusReason,Qt.BacktabFocusReason):
            self.recording=True
            self.clicked.emit()
        self.update()
    def focusOutEvent(self,event):
        super().focusOutEvent(event)
        self.update()
    def paintEvent(self,event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self.capture:
            highlighted = self.hasFocus() or self.recording or (classic_theme() and self.underMouse())
            painter.setPen(QPen(color("dialog_focus" if highlighted else "border"), 2 if highlighted else 1.6))
            gradient = QLinearGradient(0,0,0,self.height())
            gradient.setColorAt(0,color("field")); gradient.setColorAt(1,color("window_mid"))
            painter.setBrush(gradient)
            painter.drawRect(QRectF(1,1,self.width()-2,self.height()-2))
        if self.recording or not self.keys:
            painter.setPen(color("accent" if self.recording else "muted"))
            painter.drawText(self.rect(),Qt.AlignCenter,"Press keys…" if self.recording else "Click to record shortcut")
            return
        layout = KeycapLayout(self.keys)
        maximum = 1.15 if large_mode() and self.height() >= 50 and not self.capture else 1
        scale = min(maximum, (self.width()-12)/max(1, layout.width))
        left = (self.width()-layout.width*scale)/2 if self.capture else 4
        painter.translate(left, (self.height()-layout.height*scale)/2)
        painter.scale(scale, scale)
        layout.paint(painter)


class FavoriteBox(QCheckBox):
    def paintEvent(self,event):
        painter=QPainter(self)
        font=QFont("Segoe UI Symbol")
        font.setPixelSize(35 if large_mode() else 25)
        painter.setFont(font)
        if uses_icon_highlight(self):
            # Keep the star's center and silhouette fixed across both states.
            highlighted = icon_highlighted(self)
            star = QPainterPath()
            star.moveTo(0, -10)
            for x, y in ((2.4, -3.1), (10, -3.1), (3.9, 1.5), (6.2, 9),
                         (0, 4.5), (-6.2, 9), (-3.9, 1.5), (-10, -3.1), (-2.4, -3.1)):
                star.lineTo(x, y)
            star.closeSubpath()
            painter.translate(QRectF(self.rect()).center())
            scale = 1.35 if large_mode() else 1.0
            if highlighted:
                scale *= ICON_HIGHLIGHT_SCALE
            painter.scale(scale, scale)
            painter.setRenderHint(QPainter.Antialiasing)
            role = "favorite" if self.isChecked() else "text"
            pen = QPen(color("icon_highlight" if highlighted else role), 1.5)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            if self.isChecked():
                painter.setBrush(color("favorite"))
            painter.drawPath(star.translated(0, 0.5))
            return
        role="favorite" if self.isChecked() else "text"
        painter.setPen(color(role if self.isEnabled() else "disabled"))
        painter.drawText(self.rect(),Qt.AlignCenter,"★" if self.isChecked() else "☆")
        if self.hasFocus():
            painter.setPen(color("focus"))
            painter.drawRect(self.rect().adjusted(0,0,-1,-1))

    def hitButton(self,pos):
        return self.rect().contains(pos)


class CheckListDelegate(QStyledItemDelegate):
    """Mark the current checkbox without outlining the whole list row."""

    def __init__(self, parent, *, inset=False):
        super().__init__(parent)
        self.inset = inset

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        if option.state & QStyle.State_HasFocus or (classic_theme() and option.state & QStyle.State_MouseOver):
            item = QStyleOptionViewItem(option)
            self.initStyleOption(item, index)
            rect = item.widget.style().subElementRect(QStyle.SE_ItemViewItemCheckIndicator,
                                                       item, item.widget)
            painter.save()
            pen = QPen(color("dialog_focus"), 2)
            if self.inset:
                pen.setJoinStyle(Qt.MiterJoin)
                rect.adjust(1, 1, -1, -1)
            else:
                rect.adjust(-2, -2, 1, 1)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(rect)
            painter.restore()


class ShortcutDelegate(QStyledItemDelegate):
    """Recycle persistent editors as rows enter and leave the viewport."""
    columns=(0,1,5,6,9,7,8)
    actions={9:("chart","Show usage for"), 7:("pencil","Edit"), 8:("trash","Delete")}

    def __init__(self,window):
        super().__init__(window.table)
        self.window=window
        self.available={column:[] for column in self.columns}

    def paint(self,painter,option,index):
        if index.column()==2:
            option.font.setWeight(QFont.Bold)
        super().paint(painter,option,index)

    def createEditor(self,parent,option,index):
        column=index.column()
        pool=self.available[column]
        widget=None
        while pool:
            candidate=pool.pop()
            try:
                candidate.objectName()
            except RuntimeError:
                continue
            widget=candidate
            break
        if widget is None:
            if column in (0,6):
                widget=QWidget(parent)
                layout=QHBoxLayout(widget)
                layout.setContentsMargins(0,0,0,0)
                layout.setAlignment(Qt.AlignCenter)
                check=QCheckBox() if column==0 else FavoriteBox()
                if column == 6:
                    check.installEventFilter(self)
                layout.addWidget(check)
                callback=self.window.toggle_enabled if column==0 else self.window.update_favorite
                check.toggled.connect(lambda checked:callback(widget.sid,checked))
            elif column==1:
                widget=KeyCaps(parent=parent)
                widget.setAttribute(Qt.WA_TransparentForMouseEvents)
            elif column==5:
                widget=PriorityPicker(self.shortcut(index))
                widget.setParent(parent)
                widget.currentIndexChanged.connect(lambda value:self.window.update_priority(widget.sid,value+1))
            else:
                widget=icon_button(self.actions[column][0],"",size=20,button_type=CatalogIconButton)
                widget.setMaximumSize(16777215,16777215)
                widget.setMinimumSize(0,0)
                widget.setParent(parent)
                callback={9:self.window.open_usage, 7:self.window.open_editor, 8:self.window.delete}[column]
                widget.clicked.connect(lambda:callback(widget.sid))
        widget.control_column=column
        if column == 5 or column in self.actions:
            widget.installEventFilter(self)
        self.size_editor(widget)
        return widget

    def size_editor(self, widget):
        """Apply current dimensions to visible and recycled row controls."""
        column = widget.control_column
        if column == 6:
            size = 36 if large_mode() else 30
            widget.findChild(FavoriteBox).setFixedSize(size, size)
        elif column == 1:
            widget.setMinimumHeight(38 if large_mode() else 30)
        elif column in self.actions:
            size = 27 if large_mode() else 20
            widget.setIconSize(QSize(size, size))

    def shortcut(self,index):
        sid=index.siblingAtColumn(0).data(Qt.UserRole)
        return self.window.shortcuts[self.window.shortcut_index[sid]]

    def setEditorData(self,widget,index):
        column=index.column()
        s=self.shortcut(index)
        widget.sid=s.id
        if column in (0,5,6):
            widget.setEnabled(not s.reference_only)
        if column in (0,6):
            check=widget.findChild(QCheckBox)
            if column == 0:
                check.setAccessibleDescription("Reference shortcuts can't be activated." if s.reference_only else "")
            else:
                check.setToolTip("Reference only. Edit to allow practice." if s.reference_only else
                                 "You can choose to train all favorite shortcuts in the application easily")
            check.setAccessibleName(f"Enable {s.action}" if column==0 else f"Favorite {s.action}")
            with QSignalBlocker(check):
                check.setChecked(s.enabled if column==0 else s.favorite)
        elif column==1:
            widget.set_keys(s.display_keys)
        elif column==5:
            widget.setAccessibleName(f"Priority {s.action}")
            with QSignalBlocker(widget):
                widget.setCurrentIndex(s.priority-1)
        else:
            label=f"{self.actions[column][1]} {s.action}"
            widget.setAccessibleName(label)
            widget.setToolTip(label)

    def destroyEditor(self,widget,index):
        # Qt can invalidate the index before releasing its editor on deletion.
        column=getattr(widget,"control_column",None)
        if column is None:
            return super().destroyEditor(widget,index)
        if column==5:
            widget.hidePopup()
        if column == 5 or column in self.actions:
            widget.clearFocus()
        widget.hide()
        self.available[column].append(widget)

    def eventFilter(self,widget,event):
        # A focused editor can outlive its hover and be reused for another row.
        if event.type() in (QEvent.Leave, QEvent.Hide) and isinstance(widget, (CatalogButton, FavoriteBox, PriorityPicker)):
            # Moving from the picker into its popup must leave the list usable.
            if isinstance(widget, PriorityPicker) and event.type() == QEvent.Leave and widget.view().isVisible():
                return False
            widget.clearFocus()
            widget.update()
        # These controls save on their own signals, without Qt editing the text cells.
        return False


class AppDelegate(QStyledItemDelegate):
    def drag_snapshot(self,item,height,lifted):
        """Render the same delegate even for rows scrolled outside the viewport."""
        view=self.parent()
        viewport=view.viewport()
        ratio=viewport.devicePixelRatioF()
        pixmap=QPixmap(round(viewport.width()*ratio),round(height*ratio))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(color("surface" if lifted else "window_mid"))
        option=QStyleOptionViewItem()
        option.initFrom(view)
        option.font=view.font()
        option.rect=viewport.rect()
        option.rect.setHeight(height)
        option.state=QStyle.State_Selected if item.isSelected() and not lifted else QStyle.State_None
        with QPainter(pixmap) as painter:
            self.paint(painter,option,view.indexFromItem(item))
        return pixmap

    def paint(self,painter,option,index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = option.rect.adjusted(0,1,-3,-1)
        if option.state & QStyle.State_Selected:
            painter.fillRect(rect,color("selection"))
            painter.fillRect(rect.left(),rect.top(),5,rect.height(),color("primary"))
        elif option.state & QStyle.State_MouseOver:
            painter.fillRect(rect,color("row_hover"))
        app_icon = index.data(Qt.DecorationRole)
        compact=rect.width()<160
        if app_icon:
            size=(20 if compact else 34) if large_mode() else (18 if compact else 22)
            app_icon.paint(painter,rect.x()+(7 if compact else (24 if large_mode() else 14)),rect.center().y()-size//2,size,size)
        painter.setFont(option.font)
        painter.setPen(color("text"))
        name = index.data(Qt.DisplayRole)
        count = str(index.data(Qt.UserRole+1) or 0)
        left=(31 if compact else 72) if large_mode() else (30 if compact else 46)
        available = rect.width()-left-36
        painter.drawText(rect.adjusted(left,0,-36,0),Qt.AlignVCenter,
                         painter.fontMetrics().elidedText(name,Qt.ElideRight,available))
        painter.setPen(color("muted"))
        painter.drawText(rect.adjusted(0,0,-12,0),Qt.AlignRight|Qt.AlignVCenter,count)
        painter.restore()
    def sizeHint(self,option,index):
        return QSize(0,50 if large_mode() else 36)


STYLE_TEMPLATE = '''
QWidget { color: $text; font-family: 'Segoe UI'; font-size:13px; }
QWidget#window { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 $window,stop:0.5 $window_mid,stop:1 $window_end); }
QFrame#panel { border: 1px solid $divider; border-radius:0; background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 $panel,stop:0.5 $panel_mid,stop:1 $panel); }
QFrame#titlebar { border-bottom: 1px solid $divider; }
QDialog { background: $panel; }
QFrame#separator {background:$border; border:none;}
QFrame#tableEdge {background:$divider; border:none;}
QFrame#reminderPanel {background:$panel; border:1px solid $add_border; border-radius:0;}
QFrame#groupHeader {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 $group_top,stop:1 $group); border-top:1px solid $divider; border-radius:0;}
QLabel#reminderHeading {font-size:12px; color:$emphasis; font-weight:600;}
QTextBrowser {background:$surface; border:1px solid $divider; border-radius:0; padding:12px;}
QLabel { background: transparent; border: none; }
QLabel#heading { font-size:16px; font-weight: 600; }
QLabel#mutedText { color: $muted; }
QLabel#error { color: $error; font-size:10px; }
QLineEdit, QComboBox, QDoubleSpinBox { border: 1px solid $border; border-radius:0; padding: 5px 10px; min-height: 21px; background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 $field_top,stop:1 $field); selection-background-color: $selection; selection-color: $text; }
QLineEdit:focus,QComboBox:focus,QDoubleSpinBox:focus { border: 1px solid $accent; }
QDialog#trainingDialog QComboBox:focus, QDialog#settingsDialog QComboBox:focus,
QDialog#shortcutDialog QComboBox:focus, QDialog#shortcutDialog QFrame#panel > QLineEdit:focus,
QDialog#settingsDialog QLineEdit:focus { border:2px solid $dialog_focus; padding:4px 9px; }
QComboBox::drop-down { border:none; width:30px; }
PriorityPicker { margin:4px 8px; min-height:0; padding:0 7px; border-radius:0; combobox-popup:0; }
PriorityPicker::drop-down { width:23px; }
PriorityPicker:hover { border-color:$accent; }
QComboBox QAbstractItemView {
    background:$raised; border:1px solid $border; border-radius:0; padding:0; margin:0; outline:none;
    selection-background-color:$menu_selection; selection-color:$text;
}
QComboBox QAbstractItemView::item:hover, QComboBox QAbstractItemView::item:selected {
    background:$menu_selection; color:$text;
}
/* Anchor long lists below the field instead of using a screen-tall native menu. */
QDialog#settingsDialog QComboBox, DropdownComboBox { combobox-popup:0; }
QDialog DropdownComboBox QAbstractItemView::item { padding:4px 8px; }
QDialog#settingsDialog QComboBox QAbstractItemView::item { padding:5px 8px; }
QPushButton { border: 1px solid $border; border-radius:0; padding: 6px 12px; background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 $button_top,stop:1 $button); }
QPushButton:hover { border-color: $accent; background: $hover; }
QPushButton:pressed { background: $pressed; }
QPushButton#primary, QPushButton#editorSave, QPushButton:checked { background: $primary; color: $on_primary; border: 1px solid $primary_border; font-weight:600; }
QPushButton#primary:hover, QPushButton#editorSave:hover { background: $primary_hover; }
QPushButton:focus { border-color: $accent; }
QCheckBox#largeMode, QDialog#trainingDialog QCheckBox, QDialog#shortcutDialog QCheckBox { outline:none; padding:4px; }
QDialog#practiceDialog QPushButton:checked, QDialog#trainingDialog QPushButton:checked {
    border-color:$dialog_checked_border;
}
QDialog#shortcutDialog QCheckBox::indicator:focus,
QCheckBox#largeMode::indicator:focus, QDialog#trainingDialog QCheckBox::indicator:focus { border-color:$dialog_focus; }
QDialog#shortcutDialog QPushButton:focus,
QDialog#settingsDialog QDialogButtonBox QPushButton:focus,
QDialog#changeAppDialog QDialogButtonBox QPushButton:focus,
QDialog#practiceDialog QPushButton:focus, QDialog#trainingDialog QPushButton:focus {
    border:2px solid $dialog_focus; padding:5px 11px;
}
QPushButton#add { border: 2px solid $add_border; background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 $add_edge,stop:0.5 $add_mid,stop:1 $add_edge); font-size:14px; padding:4px 10px; }
QPushButton#iconButton { background:transparent; border:none; padding:0; }
QPushButton#iconButton:hover { background:$hover; border-radius:0; }
QListWidget { background:$field; border:1px solid $border; border-radius:0; outline:none; }
QListWidget::item { border:none; padding:4px; }
QListWidget::item:selected {background:$selection; color:$text;}
QListWidget::item:hover:!selected {background:$row_hover;}
QTreeWidget { background:$surface; border:1px solid $divider; border-radius:0; outline:none; }
QTreeWidget::item { border-bottom:1px solid $row_line; }
QTreeWidget::item:hover { background:$row_hover; }
QTreeWidget::item:selected { background:$selection; color:$text; }
QHeaderView { background:transparent; }
QHeaderView::section { background:$surface; color:$text; border:none; border-bottom:1px solid $divider; font-size:13px; font-weight:600; height:32px; }
QScrollBar:vertical { border:none; width:8px; background:$surface; margin:3px 0; }
QScrollBar::handle:vertical { background:$scroll_thumb; min-height:40px; border-radius:0; }
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical { background:none; }
QCheckBox { spacing:8px; background:transparent; }
QCheckBox::indicator, QDialog#trainingDialog QListWidget::indicator {
    width:15px; height:15px; border:1px solid $border; border-radius:0; background:$window;
}
QDialog#shortcutDialog QCheckBox::indicator,
QCheckBox#largeMode::indicator, QDialog#trainingDialog QCheckBox::indicator,
QDialog#trainingDialog QListWidget::indicator { border-width:2px; }
QCheckBox::indicator:checked, QDialog#trainingDialog QListWidget::indicator:checked {
    background:$primary; border:2px solid $primary_border;
}
QDialog#shortcutDialog QCheckBox::indicator:checked:!focus,
QCheckBox#largeMode::indicator:checked:!focus, QDialog#trainingDialog QCheckBox::indicator:checked:!focus,
QDialog#trainingDialog QListWidget::indicator:checked { border-color:$dialog_checked_border; }
QCheckBox::indicator:hover { border-color:$accent; }
QCheckBox::indicator:disabled { border-color:$divider; background:$field; }
QWidget:disabled {color:$disabled;}
QComboBox#shortcutCategory:disabled { background:$group; border-color:$divider; color:$disabled; }
QPushButton:disabled, PriorityPicker:disabled { color:$disabled; border-color:$divider; background:$field; }
QToolTip { color:$text; background:$raised; border:1px solid $border; padding:7px; font-size:13px; }
QWidget[warningTip="true"] QToolTip {
    color:$reference_red; border:1px solid $reference_red; padding:9px; font-weight:bold;
}
QMenu { background:$raised; border:1px solid $border; padding:5px; }
QMenu::item { padding:9px 24px; }
QMenu::item:selected { background:$menu_selection; }
QMessageBox { background:$panel; }
QSizeGrip { width:12px; height:12px; }
'''

from pathlib import Path
_assets = Path(__file__).with_name("assets").as_posix()
STYLE_TEMPLATE += f"""
QDialog#practiceDialog QListWidget::indicator {{
    width:13px; height:13px; border:1px solid $border; background:$window;
}}
QDialog#practiceDialog QListWidget::indicator:checked {{
    background:$primary; border-color:$primary_border; image:url({_assets}/check$check_suffix.svg);
}}
QDialog#trainingDialog QDoubleSpinBox {{ min-height:0; }}
QDialog#practiceDialog QPushButton, QDialog#trainingDialog QPushButton, QDialog#trainingDialog QDoubleSpinBox,
QDialog#settingsDialog QComboBox, QDialog#settingsDialog QDoubleSpinBox,
QDialog#settingsDialog QLineEdit, QDialog#settingsDialog QDialogButtonBox QPushButton {{
    border-radius:0;
}}
QPushButton#settingsSave, QPushButton#trainingStart, QPushButton#practiceBegin:enabled,
QPushButton#changeAppSave {{
    background:{PALETTES["light"]["primary"]}; color:$white;
    border:1px solid {PALETTES["light"]["primary_border"]}; font-weight:600;
}}
QPushButton#settingsSave:hover, QPushButton#trainingStart:hover,
QPushButton#practiceBegin:enabled:hover, QPushButton#changeAppSave:hover {{
    background:{PALETTES["light"]["primary_hover"]};
}}
QDialog#settingsDialog QPushButton#settingsSave:focus,
QDialog#trainingDialog QPushButton#trainingStart:focus,
QDialog#practiceDialog QPushButton#practiceBegin:enabled:focus,
QDialog#changeAppDialog QPushButton#changeAppSave:focus {{border-color:$blue_button_focus;}}
QComboBox::down-arrow {{ image:url({_assets}/down$arrow_suffix.svg); width:14px; height:9px; }}
QDoubleSpinBox::up-button {{ subcontrol-origin:border; subcontrol-position:top right; width:27px; border:none; margin-top:8px; margin-right:38px; }}
QDoubleSpinBox::down-button {{ subcontrol-origin:border; subcontrol-position:bottom right; width:27px; border:none; margin-bottom:8px; margin-right:38px; }}
QDoubleSpinBox::up-arrow {{ image:url({_assets}/up$arrow_suffix.svg); width:12px; height:8px; }}
QDoubleSpinBox::down-arrow {{ image:url({_assets}/down$arrow_suffix.svg); width:12px; height:8px; }}
QCheckBox::indicator:checked, QDialog#trainingDialog QListWidget::indicator:checked {{ image:url({_assets}/check$check_suffix.svg); }}
"""

STYLE_TEMPLATE += '''
QFrame#sidebar {background:$window_mid; border-right:1px solid $divider;}
QFrame#catalog, QFrame#appSection {background:$surface;}
QFrame#sidebar QPushButton, QFrame#catalog QPushButton {
    border-radius:0; background:transparent; border:none; padding:6px 10px; font-size:14px; font-weight:600;
}
QFrame#sidebar QPushButton:hover, QFrame#catalog QPushButton:hover {background:$hover;}
QFrame#sidebar QPushButton:focus, QFrame#catalog QPushButton:focus {border:1px solid $focus;}
QFrame#sidebar QLineEdit, QFrame#catalog QLineEdit {
    background:$surface; border-radius:0; padding:4px 7px; font-size:14px;
}
QFrame#catalog QLineEdit#catalogSearch {border-radius:17px; min-height:24px; padding:4px 10px;}
QFrame#sidebar QLabel#applications {font-size:14px; font-weight:bold; padding:6px 0 6px 14px;}
QFrame#sidebar[compact="true"] QLabel#applications {font-size:13px; padding:4px;}
QListWidget#appList {background:transparent; border:none; font-size:14px; font-weight:500;}
QLabel#appTitle {font-size:26px; font-weight:bold;}
QFrame#catalog QPushButton#addShortcut, QFrame#catalog QPushButton[useAddStyle="true"] {
    border:1px solid $border; padding:6px 14px;
}
QFrame#catalog QPushButton#catalogTab {border:none; border-bottom:3px solid transparent; padding:6px 12px;}
QFrame#catalog QPushButton#catalogTab:checked {color:$primary; border-bottom-color:$primary; font-weight:bold;}
QTreeWidget#catalogTable {border-radius:0; font-size:14px;}
QFrame#catalog QPushButton#iconButton {padding:0; border-radius:0;}
QFrame#catalog QPushButton#appDisclosure {padding:0; border-radius:0; color:$text;}
QFrame#catalog QPushButton#appDisclosure:hover {background:$hover;}
QFrame#catalog QPushButton#fixAppLocation {
    background:$warning_fill; color:$warning_text; border:1px solid $black;
    padding:3px 8px; font-size:12px; font-weight:500;
}
QFrame#catalog QPushButton#fixAppLocation:hover {background:$warning_hover; border:1px solid $black;}
QFrame#catalog QPushButton#fixAppLocation:pressed {background:$warning_hover; border:1px solid $black;}
QFrame#catalog QPushButton#fixAppLocation:focus {border:2px solid $black; padding:2px 7px;}
QTreeWidget#catalogTable PriorityPicker {border-radius:0; border:none; background:transparent; margin:3px; padding:0 7px; font-size:14px;}
QTreeWidget#catalogTable PriorityPicker::drop-down {width:19px;}
QTreeWidget#catalogTable PriorityPicker:hover, QTreeWidget#catalogTable PriorityPicker:focus {border:1px solid $accent;}
QTreeWidget#catalogTable QCheckBox::indicator {width:15px;height:15px;border-radius:0;}
QFrame#catalogFooter {border-top:1px solid $divider;}
QFrame#bulkActions {
    background:$selection; border:none; border-radius:9px;
}
QLabel#bulkTitle {font-weight:bold; padding:2px 12px 2px 0; border-right:1px solid $divider;}
QFrame#catalog QFrame#bulkActions QPushButton[useAddStyle="true"] {
    font-size:13px; min-width:4em; padding:4px 10px; border-radius:0;
}
QFrame#bulkActions QPushButton#bulkDelete {
    color:$white; background:$danger; border:1px solid $danger_hover;
}
QFrame#bulkActions QPushButton#bulkDelete:hover {background:$danger_hover;}
QFrame#bulkActions QPushButton#bulkDelete:focus {border-color:$white;}
QFrame#bulkActions QPushButton#bulkDelete:pressed {background:$danger;}
QLabel#selectionCount {font-weight:bold; font-size:14px;}
QFrame#catalog QPushButton#clearSelection, QFrame#catalog QPushButton#selectAll {
    color:$primary; text-decoration:underline; padding:2px 10px; border-left:1px solid $divider;
}
QFrame#catalog QPushButton#trainNow {background:$primary; color:$on_primary; padding:7px 20px;}
QFrame#catalog QPushButton#trainNow:hover {background:$primary_hover;}
QFrame#catalog QPushButton[useAddStyle="false"] {background:$passive; color:$white; padding:7px 18px;}
QFrame#catalog QPushButton[useAddStyle="false"]:hover {background:$passive_hover;}
QTreeWidget#catalogTable QCheckBox {spacing:0;}
QFrame#catalog[compact="true"] QPushButton, QFrame#sidebar[compact="true"] QPushButton,
QFrame#catalog[compact="true"] QPushButton#catalogTab, QFrame#catalog[compact="true"] QPushButton#addShortcut,
QFrame#catalog[compact="true"] QPushButton#passive, QFrame#catalog[compact="true"] QPushButton#trainNow,
QFrame#catalog[compact="true"] QPushButton#clearSelection,
QFrame#catalog[compact="true"] QPushButton#selectAll {font-size:13px; padding:4px;}
QFrame#catalog[compact="true"] QFrame#bulkActions QPushButton[useAddStyle="true"] {
    font-size:13px; padding:4px 6px;
}
QFrame#sidebar[compact="true"] QListWidget, QFrame#sidebar[compact="true"] QLineEdit,
QFrame#catalog[compact="true"] QLabel#selectionCount {font-size:13px;}
QFrame#catalog[compact="true"] QLabel#appTitle {font-size:21px;}
'''
CLASSIC_CONTROLS = '''
QTreeWidget#catalogTable QCheckBox {outline:none;}
QTreeWidget#catalogTable QCheckBox::indicator:enabled:unchecked {
    border:1px solid $border;
}
QTreeWidget#catalogTable QCheckBox::indicator:enabled:checked {
    border:none; padding:1px; background:$primary;
}
QFrame#catalog QPushButton#addShortcut, QFrame#catalog QPushButton#passive {
    background:transparent; color:$text; border:1px solid $border;
}
QPushButton:enabled:!checked:hover:!pressed {background:$field;}
QPushButton:enabled:!checked:hover:!focus {border-color:$border;}
QPushButton:enabled:checked:hover {background:$primary_hover;}
QFrame#catalog QPushButton:enabled:hover, QFrame#sidebar QPushButton:enabled:hover,
QFrame#catalog QPushButton#addShortcut:enabled:hover, QFrame#catalog QPushButton#passive:enabled:hover {
    background:rgba(0,0,0,90);
}
QFrame#catalog QPushButton#appDisclosure:enabled:hover,
QFrame#catalog QPushButton#iconButton:enabled:hover,
QPushButton#iconButton:enabled:hover {background:transparent;}
QFrame#catalog QPushButton#fixAppLocation:enabled:hover {background:$warning_hover; border:1px solid $black;}
QFrame#catalog QPushButton#fixAppLocation:enabled:focus {border:2px solid $black;}
QPushButton:enabled:focus, QPushButton#primary:focus,
QFrame#catalog QPushButton:enabled:focus, QFrame#sidebar QPushButton:enabled:focus,
QFrame#catalog QPushButton#catalogTab:focus, QFrame#catalog QPushButton#clearSelection:focus,
QFrame#catalog QPushButton#selectAll:focus,
QFrame#catalog QPushButton#addShortcut:focus, QFrame#catalog QPushButton#passive:focus,
QPushButton#practiceBegin:enabled:focus, QPushButton#iconButton:focus,
QListWidget:focus, QTreeWidget:focus,
QDialog QLineEdit:enabled:hover, QLineEdit:enabled:focus, QComboBox:enabled:hover, QComboBox:enabled:focus,
QDoubleSpinBox:enabled:hover, QDoubleSpinBox:enabled:focus,
QFrame#catalog QLineEdit:focus, QFrame#sidebar QLineEdit:focus,
QCheckBox::indicator:enabled:!checked:hover, QCheckBox::indicator:enabled:focus {
    border:2px solid $dialog_focus;
}
QComboBox QLineEdit:enabled:hover, QComboBox QLineEdit:enabled:focus,
QDoubleSpinBox QLineEdit:enabled:hover, QDoubleSpinBox QLineEdit:enabled:focus {border:none;}
'''
ICON_CONTROLS = '''
QFrame#catalog CatalogIconButton#iconButton:hover, QFrame#catalog CatalogIconButton#iconButton:focus {
    background:transparent; border:none;
}
QTreeWidget#catalogTable PriorityPicker:hover, QTreeWidget#catalogTable PriorityPicker:focus {border:none;}
QTreeWidget#catalogTable PriorityPicker::down-arrow:enabled {image:none; width:0; height:0;}
'''
SCHEME_CONTROLS = {scheme: ICON_CONTROLS for scheme in PALETTES}
SCHEME_CONTROLS["classic"] = CLASSIC_CONTROLS + ICON_CONTROLS
SCHEME_CONTROLS["github"] += '''
QFrame#catalog QPushButton#trainNow:hover {background:$passive_hover;}
'''
STYLE = stylesheet(STYLE_TEMPLATE + SCHEME_CONTROLS["classic"], PALETTES["classic"])


# Size overrides only. Color, interaction and narrow-window rules stay shared.
LARGE_STYLE = '''
QWidget {font-size:15px;}
QLabel#heading {font-size:19px;}
QLineEdit, QComboBox, QDoubleSpinBox {padding:9px 16px; min-height:27px;}
QDialog#trainingDialog QComboBox:focus, QDialog#settingsDialog QComboBox:focus,
QDialog#shortcutDialog QComboBox:focus, QDialog#shortcutDialog QFrame#panel > QLineEdit:focus,
QDialog#settingsDialog QLineEdit:focus {padding:8px 15px;}
PriorityPicker {min-height:0; padding:0 7px;}
QPushButton {padding:9px 18px;}
QDialog#shortcutDialog QPushButton:focus {padding:8px 17px;}
QPushButton#add {font-size:16px; padding:5px 16px;}
QListWidget::item {padding:6px;}
QHeaderView::section {font-size:15px; height:40px;}
QCheckBox {spacing:14px;}
QCheckBox::indicator, QTreeWidget#catalogTable QCheckBox::indicator,
QDialog#trainingDialog QListWidget::indicator {width:21px; height:21px;}
QFrame#sidebar QPushButton, QFrame#catalog QPushButton {padding:11px 16px; font-size:19px;}
QFrame#sidebar QLineEdit, QFrame#catalog QLineEdit {padding:7px 9px; font-size:19px;}
QFrame#catalog QLineEdit#catalogSearch {border-radius:22px; min-height:28px; padding:7px 13px;}
QFrame#sidebar QLabel#applications {font-size:19px; padding:11px 0 11px 22px;}
QListWidget#appList, QLabel#selectionCount {font-size:19px;}
QLabel#bulkTitle {font-size:17px;}
QFrame#catalog QFrame#bulkActions QPushButton[useAddStyle="true"] {font-size:17px; padding:7px 14px;}
QLabel#appTitle {font-size:40px;}
QFrame#catalog QPushButton#addShortcut, QFrame#catalog QPushButton[useAddStyle="true"] {padding:10px 24px;}
QFrame#catalog QPushButton#catalogTab {border-bottom-width:5px; padding:10px 18px;}
QTreeWidget#catalogTable {font-size:18px;}
QTreeWidget#catalogTable PriorityPicker {margin:5px; padding:0 12px; font-size:17px;}
QFrame#catalog QPushButton#clearSelection, QFrame#catalog QPushButton#selectAll {padding:2px 16px;}
QFrame#catalog QPushButton#trainNow {padding:13px 35px;}
QFrame#catalog QPushButton[useAddStyle="false"] {padding:13px 29px;}
QFrame#catalog QPushButton#fixAppLocation {padding:5px 10px; font-size:14px;}
QFrame#catalog QPushButton#fixAppLocation:focus {padding:4px 9px;}
'''
