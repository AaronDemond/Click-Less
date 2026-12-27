"""Per-shortcut daily usage, drawn with the app's existing Qt theme."""
from math import ceil

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from .storage import format_recall_score
from .theme import color
from .widgets import ElidingLabel


def usage_text(count):
    return f"{count:,} use" if count == 1 else f"{count:,} uses"


class DailyChart(QWidget):
    hovered = Signal(int)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(360, 190)
        self.setAccessibleName("Uses per day")
        self.setMouseTracking(True)
        self.history = []
        self.resets = set()
        self.selected = None
        self.plot = QRectF()

    def set_history(self, history, resets=None):
        self.history = history
        self.resets = {day for day in (resets or ())}
        self.selected = None
        self.update()

    def mouseMoveEvent(self, event):
        if not self.plot.contains(event.position()):
            self.select(None)
            return
        fraction = (event.position().x() - self.plot.left()) / self.plot.width()
        self.select(round(fraction * (len(self.history) - 1)))

    def leaveEvent(self, event):
        self.select(None)

    def select(self, index):
        if self.selected != index:
            self.selected = index
            self.hovered.emit(-1 if index is None else index)
            self.update()

    def paintEvent(self, event):
        if not self.history:
            return
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            font = painter.font()
            font.setPixelSize(13)
            painter.setFont(font)
            self.draw_chart(painter)

    def draw_chart(self, painter):
        # Use whole-number ticks even when the highest count is just one.
        peak = max(count for _, count in self.history)
        step = max(1, ceil(peak / 5))
        ticks = max(1, ceil(peak / step))
        top = step * ticks
        chart_font = painter.font()
        margin = max(32, painter.fontMetrics().horizontalAdvance(f"{top:,}") + 12)
        top_pad = 28 if self.resets else 12
        self.plot = plot = QRectF(self.rect()).adjusted(margin, top_pad, -32, -34)
        muted = color("muted")
        divider = color("divider")
        accent = color("accent")
        for i in range(ticks + 1):
            y = plot.bottom() - i * plot.height() / ticks
            painter.setPen(divider)
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(muted)
            painter.drawText(QRectF(0, y-10, margin-10, 20),
                             Qt.AlignRight | Qt.AlignVCenter, f"{i*step:,}")

        last = len(self.history) - 1
        points = [
            QPointF(plot.left() + plot.width() * (i / last if last else 0.5),
                    plot.bottom() - plot.height() * count / top)
            for i, (_, count) in enumerate(self.history)
        ]
        # Thin labels independently of the line, which always includes every day.
        years = self.history[0][0].year != self.history[-1][0].year
        intervals = min(last, max(1, int(plot.width() / (82 if years else 64))))
        for tick in range(intervals + 1):
            i = round(tick * last / max(1, intervals))
            day = self.history[i][0]
            label = day.strftime("%b %d") if not years else day.strftime("%m/%d/%y")
            painter.drawText(QRectF(points[i].x()-32, plot.bottom()+9, 64, 22),
                             Qt.AlignCenter, label)

        line = QPainterPath(points[0])
        for point in points[1:]:
            line.lineTo(point)
        fill = QPainterPath(line)
        fill.lineTo(points[-1].x(), plot.bottom())
        fill.lineTo(points[0].x(), plot.bottom())
        gradient = QLinearGradient(plot.topLeft(), plot.bottomLeft())
        tint = color("accent")
        tint.setAlpha(64)
        gradient.setColorAt(0, tint)
        tint.setAlpha(0)
        gradient.setColorAt(1, tint)
        painter.fillPath(fill, gradient)
        painter.setPen(QPen(accent, 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPath(line)
        painter.setBrush(color("surface"))
        if last * 14 < plot.width():
            for point in points:
                painter.drawEllipse(point, 3, 3)
        reset_color = color("favorite")
        reset_pen = QPen(reset_color, 2, Qt.SolidLine)
        reset_font = painter.font()
        reset_font.setPixelSize(12)
        reset_label = "reset"
        for index, (day, _) in enumerate(self.history):
            if day not in self.resets:
                continue
            point = points[index]
            painter.setPen(reset_pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(point, 8, 8)
            painter.setFont(reset_font)
            painter.setPen(reset_color)
            text_width = painter.fontMetrics().horizontalAdvance(reset_label)
            text_x = min(max(2, point.x() - text_width / 2), self.rect().right() - text_width - 2)
            painter.drawText(QRectF(text_x, point.y() - 26, text_width, 16),
                             Qt.AlignCenter, reset_label)
            painter.setFont(chart_font)
        if self.selected is not None:
            point = points[self.selected]
            painter.setPen(QPen(muted, 1, Qt.DashLine))
            painter.drawLine(QPointF(point.x(), plot.top()), QPointF(point.x(), plot.bottom()))
            painter.setPen(QPen(accent, 3))
            painter.drawEllipse(point, 5, 5)
        if not peak:
            painter.setPen(muted)
            painter.drawText(plot, Qt.AlignCenter, "No uses recorded in this range")


class UsageDialog(QDialog):
    def __init__(self, parent, shortcut, app_name, keys):
        super().__init__(parent)
        self.store = parent.store
        self.shortcut_id = shortcut.id
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("Shortcut usage")
        self.setObjectName("window")
        self.resize(680, 440)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)
        for text, style in ((shortcut.action, "heading"), (f"{app_name}  ·  {keys}", "mutedText")):
            label = ElidingLabel()
            label.setObjectName(style)
            label.set_full_text(text)
            label.setToolTip(text)
            layout.addWidget(label)

        scores = QHBoxLayout()
        scores.setSpacing(18)
        self.passive_score = QLabel()
        self.train_score = QLabel()
        for label, name in ((self.passive_score, "Passive recall"), (self.train_score, "Train recall")):
            label.setObjectName("mutedText")
            label.setAccessibleName(name)
            scores.addWidget(label)
        scores.addStretch()
        layout.addLayout(scores)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Uses per day"))
        controls.addStretch()
        self.ranges = QButtonGroup(self)
        for days, name in ((7, "7 days"), (30, "30 days"), (0, "All time")):
            button = QPushButton(name)
            button.setAutoDefault(False)
            button.setCheckable(True)
            button.setStyleSheet("QPushButton { padding: 5px 12px; }")
            self.ranges.addButton(button, days)
            controls.addWidget(button)
        self.ranges.button(7).setChecked(True)
        self.ranges.idClicked.connect(self.refresh)
        layout.addLayout(controls)

        panel = QFrame()
        panel.setObjectName("panel")
        graph = QVBoxLayout(panel)
        self.chart = DailyChart()
        self.chart.hovered.connect(self.show_detail)
        graph.addWidget(self.chart)
        layout.addWidget(panel, 1)
        footer = QHBoxLayout()
        self.detail = QLabel()
        footer.addWidget(self.detail, 1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        footer.addWidget(close)
        layout.addLayout(footer)
        self.refresh()

    def on_usage(self, shortcut_id):
        if self.isVisible() and shortcut_id == self.shortcut_id:
            self.refresh()

    def refresh(self):
        days = self.ranges.checkedId() or None
        history = self.store.usage_history(self.shortcut_id, days)
        visible = {day for day, _ in history}
        resets = [day for day in self.store.usage_reset_days(self.shortcut_id) if day in visible]
        self.chart.set_history(history, resets)
        self.refresh_scores()
        self.show_detail(-1)

    def refresh_scores(self):
        passive = format_recall_score(*self.store.recall_score("passive", self.shortcut_id))
        train = format_recall_score(*self.store.recall_score("train", self.shortcut_id))
        self.passive_score.setText(f"Passive recall  {passive}")
        self.train_score.setText(f"Train recall  {train}")

    def show_detail(self, index):
        history = self.chart.history
        reset_note = ""
        if index < 0:
            first, last = history[0][0], history[-1][0]
            span = f"{first:%b %d, %Y} – {last:%b %d, %Y}" if first != last else f"{last:%b %d, %Y}"
            count = sum(value for _, value in history)
            reset_days = [day for day, _ in history if day in self.chart.resets]
            if len(reset_days) == 1:
                reset_note = f"  ·  Times Used reset on {reset_days[0]:%b %d, %Y}"
            elif reset_days:
                reset_note = f"  ·  Times Used reset on {len(reset_days)} days"
        else:
            day, count = history[index]
            span = f"{day:%A, %b %d, %Y}"
            if day in self.chart.resets:
                reset_note = "  ·  Times Used reset"
        self.detail.setText(f"{span}  ·  {usage_text(count)}{reset_note}")
