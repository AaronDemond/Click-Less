"""Overall Passive and Train recall scores in one two-column popup."""
import sqlite3
from datetime import date, datetime, timedelta

from PySide6.QtCore import QEvent, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout,
    QWidget,
)

from .recall_chart import (
    RecallChart, RecallLegend, add_range_buttons, calendar_days, earliest_recall_day,
    empty_recall_message, fit_dialog_to_screen, range_days, range_score, recall_detail_text,
)
from .storage import format_recall_score
from .theme import color


SCORE_COLORS = {
    "purple": ("#c084fc", "#7e22ce"),
    "green": ("#4ade80", "#15803d"),
    "blue": ("#60a5fa", "#1d4ed8"),
    "yellow": ("#facc15", "#a16207"),
    "red": ("#f87171", "#b91c1c"),
}


def score_rating(percent):
    """Map a recall percentage onto the Score V1 color bands."""
    if percent >= 94:
        return "purple"
    if percent >= 85:
        return "green"
    if percent >= 70:
        return "blue"
    if percent >= 50:
        return "yellow"
    return "red"


def score_rating_color(percent):
    """Return a rating color that stays readable on the active window surface."""
    dark = color("surface").lightnessF() <= 0.55
    return SCORE_COLORS[score_rating(percent)][0 if dark else 1]


SCORE_BANDS = (
    (0, 50, "red"),
    (50, 70, "yellow"),
    (70, 85, "blue"),
    (85, 94, "green"),
    (94, 100, "purple"),
)


class ScoreRangeBar(QWidget):
    """Show the 0–100 rating colors. A hover marker appears only for the active score box."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(46)
        self.setAccessibleName("Recall score color range")
        self.passive = None
        self.train = None
        self.marker = None

    def set_scores(self, passive, train):
        self.passive = passive
        self.train = train
        if self.marker == "passive" and passive is None:
            self.marker = None
        if self.marker == "train" and train is None:
            self.marker = None
        self.update()

    def set_marker(self, which):
        percent = self.passive if which == "passive" else self.train if which == "train" else None
        self.marker = which if percent is not None else None
        self.update()

    def paintEvent(self, event):
        dark = color("surface").lightnessF() <= 0.55
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            left, right = 0, self.width()
            width = max(1, right - left)
            bar = QRectF(left, 16, width, 12)
            for start, end, name in SCORE_BANDS:
                x = left + width * start / 100
                band = QRectF(x, bar.top(), width * (end - start) / 100, bar.height())
                painter.fillRect(band, QColor(SCORE_COLORS[name][0 if dark else 1]))
            painter.setPen(color("muted"))
            painter.drawText(QRectF(left, 30, 28, 16), Qt.AlignLeft | Qt.AlignVCenter, "0")
            painter.drawText(QRectF(right - 28, 30, 28, 16), Qt.AlignRight | Qt.AlignVCenter, "100")
            percent = self.passive if self.marker == "passive" else self.train if self.marker == "train" else None
            self.draw_marker(painter, percent, left, width, bar)

    def draw_marker(self, painter, percent, left, width, bar):
        if percent is None:
            return
        x = left + width * max(0, min(100, percent)) / 100
        top, bottom = bar.top() - 5, bar.bottom() + 5
        painter.setPen(QPen(QColor("#ffffff"), 5, Qt.SolidLine, Qt.FlatCap))
        painter.drawLine(int(x), int(top), int(x), int(bottom))
        painter.setPen(QPen(QColor("#000000"), 3, Qt.SolidLine, Qt.FlatCap))
        painter.drawLine(int(x), int(top), int(x), int(bottom))


class ScoreDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.store = parent.store
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("Recall scores")
        self.setObjectName("window")
        fit_dialog_to_screen(self, 680, 720, opening=True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(16)

        columns = QHBoxLayout()
        columns.setSpacing(16)
        self.passive_panel, self.passive_title, self.passive_value = self.add_column(columns, "Passive Recall")
        self.train_panel, self.train_title, self.train_value = self.add_column(columns, "Training Recall")
        for widget in (self.passive_panel, self.passive_title, self.passive_value,
                       self.train_panel, self.train_title, self.train_value):
            widget.setMouseTracking(True)
            widget.installEventFilter(self)
        self.passive_value.setToolTip("All scored attempts")
        self.train_value.setToolTip("All scored attempts")
        layout.addLayout(columns)

        self.range_bar = ScoreRangeBar()
        layout.addWidget(self.range_bar)

        heading = QHBoxLayout()
        title = QLabel("Recall over time")
        title.setObjectName("heading")
        heading.addWidget(title)
        heading.addStretch()
        self.ranges = QButtonGroup(self)
        add_range_buttons(self.ranges, heading)
        self.ranges.idClicked.connect(self.refresh)
        layout.addLayout(heading)
        layout.addWidget(RecallLegend())

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        charts = QVBoxLayout(body)
        charts.setContentsMargins(0, 0, 0, 0)
        charts.setSpacing(12)
        panel = QFrame()
        panel.setObjectName("panel")
        graph = QVBoxLayout(panel)
        self.recall_chart = RecallChart()
        self.recall_chart.hovered.connect(self.show_recall_detail)
        graph.addWidget(self.recall_chart)
        charts.addWidget(panel, 1)
        self.recall_detail = QLabel()
        self.recall_detail.setWordWrap(True)
        charts.addWidget(self.recall_detail)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)

        stats = QFrame()
        stats.setObjectName("panel")
        stats_layout = QVBoxLayout(stats)
        stats_layout.setContentsMargins(16, 12, 16, 12)
        stats_layout.setSpacing(6)
        self.most_used_value = self.add_stat(stats_layout, "Most used shortcut")
        self.never_used_value = self.add_stat(stats_layout, "Shortcuts never used")
        self.last_added_value = self.add_stat(stats_layout, "Last shortcut added")
        self.total_value = self.add_stat(stats_layout, "Total shortcuts")
        layout.addWidget(stats)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addStretch()
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.accept)
        footer.addWidget(self.close_button)
        layout.addLayout(footer)
        previous = None
        for days in (7, 30, 0):
            button = self.ranges.button(days)
            if previous is not None:
                QWidget.setTabOrder(previous, button)
            previous = button
        QWidget.setTabOrder(previous, self.close_button)
        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        fit_dialog_to_screen(self, 680, 720)

    def add_column(self, columns, title):
        panel = QFrame()
        panel.setObjectName("panel")
        panel.setMinimumHeight(120)
        panel.setMinimumWidth(200)
        column = QVBoxLayout(panel)
        column.setContentsMargins(18, 18, 18, 18)
        column.setSpacing(12)
        heading = QLabel(title)
        heading.setObjectName("heading")
        heading.setAlignment(Qt.AlignCenter)
        heading.setAccessibleName(title)
        value = QLabel()
        value.setAlignment(Qt.AlignCenter)
        value.setAccessibleName(f"{title} percentage")
        value.setMinimumWidth(120)
        column.addStretch()
        column.addWidget(heading)
        column.addWidget(value)
        column.addStretch()
        columns.addWidget(panel, 1)
        return panel, heading, value

    def add_stat(self, layout, title):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        label = QLabel(title)
        label.setObjectName("heading")
        value = QLabel()
        value.setWordWrap(True)
        value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        value.setAccessibleName(title)
        row.addWidget(label)
        row.addWidget(value, 1)
        layout.addLayout(row)
        return value

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Enter:
            if watched in (self.passive_panel, self.passive_title, self.passive_value):
                self.range_bar.set_marker("passive")
            elif watched in (self.train_panel, self.train_title, self.train_value):
                self.range_bar.set_marker("train")
        elif event.type() == QEvent.Leave:
            if watched in (self.passive_panel, self.passive_title, self.passive_value,
                           self.train_panel, self.train_title, self.train_value):
                hovered = self.childAt(self.mapFromGlobal(self.cursor().pos()))
                if hovered not in (self.passive_panel, self.passive_title, self.passive_value,
                                   self.train_panel, self.train_title, self.train_value):
                    self.range_bar.set_marker(None)
        return super().eventFilter(watched, event)

    def refresh(self):
        self.refresh_recall_chart()
        self.refresh_catalog_stats()

    def refresh_catalog_stats(self):
        try:
            stats = self.store.catalog_stats()
        except sqlite3.Error:
            for label in (self.most_used_value, self.never_used_value,
                          self.last_added_value, self.total_value):
                label.setText("unknown")
            return
        self.most_used_value.setText(format_most_used(stats["most_used"]))
        self.never_used_value.setText(f"{stats['never_used']:,}")
        self.last_added_value.setText(
            format_last_added(stats["last_added"], stats["last_added_at"]))
        self.total_value.setText(f"{stats['total']:,}")

    def refresh_recall_chart(self):
        today = date.today()
        days = range_days(self.ranges.checkedId())
        recall_error = False
        recall_all = {"passive": {}, "train": {}}
        recall_range = {"passive": {}, "train": {}}
        try:
            recall_all = self.store.recall_history(None, None, today=today)
            recall_range = recall_all if days is None else self.store.recall_history(
                None, days, today=today)
        except sqlite3.Error:
            recall_error = True
        if recall_error:
            passive = self.store.recall_score("passive")
            train = self.store.recall_score("train")
        else:
            passive = range_score(recall_range, "passive")
            train = range_score(recall_range, "train")
        self.show_score(self.passive_value, *passive)
        self.show_score(self.train_value, *train)
        self.range_bar.set_scores(
            None if not passive[1] else 100.0 * passive[0] / passive[1],
            None if not train[1] else 100.0 * train[0] / train[1])
        tooltip = {
            7: "Scored attempts in the last 7 days",
            30: "Scored attempts in the last 30 days",
        }.get(days, "All scored attempts")
        self.passive_value.setToolTip(tooltip)
        self.train_value.setToolTip(tooltip)
        if days is None:
            start = earliest_recall_day(recall_all) or today
        else:
            start = today - timedelta(days=days - 1)
        chart_days = calendar_days(start, today)
        message = empty_recall_message(error=recall_error)
        shown = {"passive": {}, "train": {}} if recall_error else recall_range
        self.recall_chart.set_history(chart_days, shown, message)
        self.show_recall_detail(-1)

    def show_recall_detail(self, index):
        text = recall_detail_text(self.recall_chart.days, self.recall_chart.history, index)
        self.recall_detail.setText(text)
        if index is None or index < 0:
            self.recall_chart.setAccessibleDescription(text)

    def show_score(self, label, successes, attempts):
        text = format_recall_score(successes, attempts)
        label.setText(text)
        if not attempts:
            label.setStyleSheet(f"font-size: 42px; font-weight: 700; color: {color('muted').name()};")
            return
        percent = 100.0 * successes / attempts
        label.setStyleSheet(
            f"font-size: 42px; font-weight: 700; color: {score_rating_color(percent)};")


def format_most_used(rows):
    """Name the shortcut or shortcuts with the highest Times Used total."""
    if not rows:
        return "None"
    names = [f"{row['action']} · {row['app_name']}" for row in rows]
    uses = rows[0]["uses"]
    unit = "use" if uses == 1 else "uses"
    return f"{', '.join(names)} · {uses:,} {unit}"


def format_added_at(value):
    """Show a stored local timestamp in a short readable form."""
    stamp = None
    for pattern in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
        try:
            stamp = datetime.strptime(value, pattern)
            break
        except (TypeError, ValueError):
            continue
    if stamp is None:
        return value or "unknown"
    hour = stamp.strftime("%I").lstrip("0") or "12"
    return f"{stamp.strftime('%b')} {stamp.day}, {stamp.year}, {hour}:{stamp.strftime('%M %p')}"


def format_last_added(rows, added_at):
    """Describe the latest dated addition, or unknown when none is stored."""
    if not rows or not added_at:
        return "unknown"
    when = format_added_at(added_at)
    if len(rows) == 1:
        row = rows[0]
        return f"{row['action']} · {row['app_name']} · {when}"
    apps = []
    for row in rows:
        if row["app_name"] not in apps:
            apps.append(row["app_name"])
    return f"Multiple shortcuts added for {', '.join(apps)} · {when}"
