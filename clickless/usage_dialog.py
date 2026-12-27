"""Per-shortcut daily usage, drawn with the app's existing Qt theme."""
import sqlite3
from datetime import date
from math import ceil

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from .recall_chart import (
    CHART_MIN_HEIGHT, RecallChart, RecallLegend, add_range_buttons, axis_date_labels,
    chart_metrics, earliest_recall_day, empty_recall_message, fit_dialog_to_screen,
    range_days, range_score, recall_detail_text,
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
        self.setMinimumSize(360, max(190, CHART_MIN_HEIGHT))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAccessibleName("Uses per day")
        self.setMouseTracking(True)
        self.history = []
        self.resets = set()
        self.selected = None
        self.plot = QRectF()
        self.forced_left_margin = None

    def set_history(self, history, resets=None):
        self.history = history
        self.resets = {day for day in (resets or ())}
        self.selected = None
        self.update()

    def natural_left_margin(self, metrics=None):
        metrics = metrics or chart_metrics()
        peak = max((count for _, count in self.history), default=0)
        step = max(1, ceil(peak / 5))
        ticks = max(1, ceil(peak / step))
        top = step * ticks
        return max(32, metrics.horizontalAdvance(f"{top:,}") + 12)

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
        margin = self.forced_left_margin if self.forced_left_margin is not None else max(
            32, painter.fontMetrics().horizontalAdvance(f"{top:,}") + 12)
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
        days = [day for day, _ in self.history]
        for i, label in axis_date_labels(days, plot.width()):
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


class UsageDialog(QDialog):
    def __init__(self, parent, shortcut, app_name, keys):
        super().__init__(parent)
        self.store = parent.store
        self.shortcut = shortcut
        self.shortcut_id = shortcut.id
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("Shortcut usage")
        self.setObjectName("window")
        fit_dialog_to_screen(self, 680, 700, opening=True)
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
        self.ranges = QButtonGroup(self)
        add_range_buttons(self.ranges, scores)
        self.ranges.idClicked.connect(self.refresh)
        layout.addLayout(scores)

        scroll = QScrollArea()
        self.scroll = scroll
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        charts = QVBoxLayout(body)
        charts.setContentsMargins(0, 0, 0, 0)
        charts.setSpacing(12)

        uses_heading = QLabel("Uses per day")
        uses_heading.setObjectName("heading")
        charts.addWidget(uses_heading)
        uses_panel = QFrame()
        uses_panel.setObjectName("panel")
        uses_graph = QVBoxLayout(uses_panel)
        self.chart = DailyChart()
        self.chart.hovered.connect(self.show_detail)
        uses_graph.addWidget(self.chart)
        charts.addWidget(uses_panel, 1)
        self.detail = QLabel()
        self.detail.setWordWrap(True)
        charts.addWidget(self.detail)

        recall_heading = QLabel("Recall over time")
        recall_heading.setObjectName("heading")
        charts.addWidget(recall_heading)
        charts.addWidget(RecallLegend())
        recall_panel = QFrame()
        recall_panel.setObjectName("panel")
        recall_graph = QVBoxLayout(recall_panel)
        self.recall_chart = RecallChart()
        self.recall_chart.hovered.connect(self.show_recall_detail)
        recall_graph.addWidget(self.recall_chart)
        charts.addWidget(recall_panel, 1)
        self.recall_detail = QLabel()
        self.recall_detail.setWordWrap(True)
        self.recall_detail.setMinimumHeight(20)
        charts.addWidget(self.recall_detail)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)

        footer = QHBoxLayout()
        footer.addStretch()
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        footer.addWidget(close)
        layout.addLayout(footer)
        self.close_button = close
        previous = None
        for days, _name in ((7, "7 days"), (30, "30 days"), (0, "All time")):
            button = self.ranges.button(days)
            if previous is not None:
                QWidget.setTabOrder(previous, button)
            previous = button
        QWidget.setTabOrder(previous, close)
        self.refresh()
        fit_dialog_to_screen(self, max(680, self.minimumSizeHint().width()), 760, opening=True)

    def showEvent(self, event):
        super().showEvent(event)
        self.fit_to_content()

    def fit_to_content(self):
        overflow = self.scroll.widget().minimumSizeHint().height() - self.scroll.viewport().height()
        if overflow > 0:
            fit_dialog_to_screen(self, self.width(), self.height() + overflow + 12, opening=True)
        else:
            fit_dialog_to_screen(self, self.width(), self.height())

    def on_usage(self, shortcut_id):
        if self.isVisible() and shortcut_id == self.shortcut_id:
            self.refresh()

    def current_shortcut(self):
        parent = self.parent()
        shortcuts = getattr(parent, "shortcuts", None)
        index = getattr(parent, "shortcut_index", {}).get(self.shortcut_id)
        if shortcuts is not None and index is not None:
            return shortcuts[index]
        return self.shortcut

    def refresh(self):
        today = date.today()
        days = range_days(self.ranges.checkedId())
        recall_error = False
        recall_all = {"passive": {}, "train": {}}
        recall_range = {"passive": {}, "train": {}}
        try:
            recall_all = self.store.recall_history(self.shortcut_id, None, today=today)
            recall_range = recall_all if days is None else self.store.recall_history(
                self.shortcut_id, days, today=today)
        except sqlite3.Error:
            recall_error = True

        start = None
        if days is None:
            first_attempt = earliest_recall_day(recall_all)
            if first_attempt is not None:
                start = first_attempt
        history = self.store.usage_history(self.shortcut_id, days, today=today, start=start)
        visible = {day for day, _ in history}
        resets = [day for day in self.store.usage_reset_days(self.shortcut_id) if day in visible]
        self.chart.set_history(history, resets)

        chart_days = [day for day, _ in history] or [today]
        reference = self.current_shortcut().reference_only
        message = empty_recall_message(error=recall_error)
        shown = {"passive": {}, "train": {}} if recall_error or reference else recall_range
        self.recall_chart.set_history(chart_days, shown, message)
        self.align_chart_margins()
        self.refresh_scores()
        self.show_detail(-1)
        self.show_recall_detail(-1)

    def align_chart_margins(self):
        metrics = chart_metrics()
        shared = max(self.chart.natural_left_margin(metrics),
                     self.recall_chart.natural_left_margin(metrics))
        self.chart.forced_left_margin = shared
        self.recall_chart.forced_left_margin = shared
        self.chart.update()
        self.recall_chart.update()

    def refresh_scores(self):
        today = date.today()
        days = range_days(self.ranges.checkedId())
        try:
            history = self.store.recall_history(self.shortcut_id, days, today=today)
            passive = format_recall_score(*range_score(history, "passive"))
            train = format_recall_score(*range_score(history, "train"))
        except sqlite3.Error:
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

    def show_recall_detail(self, index):
        text = recall_detail_text(self.recall_chart.days, self.recall_chart.history, index)
        self.recall_detail.setText(text)
        if index is None or index < 0:
            self.recall_chart.setAccessibleDescription(text)
