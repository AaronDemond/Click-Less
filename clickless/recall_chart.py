"""Daily recall chart, range buttons and detail text shared by both score windows."""
from datetime import timedelta

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget,
)

from .storage import format_recall_score
from .theme import color

LOAD_ERROR = "Could not load recall history."
RANGE_CHOICES = ((7, "7 days"), (30, "30 days"), (0, "All time"))
CHART_MIN_HEIGHT = 190
CHART_FONT_PX = 13
RIGHT_MARGIN = 32
BOTTOM_MARGIN = 34


def chart_font():
    font = QFont()
    font.setPixelSize(CHART_FONT_PX)
    return font


def chart_metrics():
    return QFontMetrics(chart_font())


def calendar_days(start, end):
    days = []
    day = start
    while day <= end:
        days.append(day)
        day += timedelta(days=1)
    return days


def axis_date_labels(days, plot_width):
    last = len(days) - 1
    years = days[0].year != days[-1].year
    intervals = min(last, max(1, int(plot_width / (82 if years else 64))))
    labels = []
    for tick in range(intervals + 1):
        index = round(tick * last / max(1, intervals))
        day = days[index]
        label = day.strftime("%b %d") if not years else day.strftime("%m/%d/%y")
        labels.append((index, label))
    return labels


def mode_totals(samples, days):
    successes = attempts = 0
    for day in days:
        sample = samples.get(day)
        if sample:
            successes += sample[0]
            attempts += sample[1]
    return successes, attempts


def range_score(history, mode):
    successes = attempts = 0
    for sample in history.get(mode, {}).values():
        successes += sample[0]
        attempts += sample[1]
    return successes, attempts


def mode_phrase(name, successes, attempts):
    if not attempts:
        return f"{name} no score"
    return f"{name} {format_recall_score(successes, attempts)} ({successes}/{attempts})"


def recall_detail_text(days, history, index=-1):
    if not days:
        return ""
    if index is None or index < 0:
        first, last = days[0], days[-1]
        span = f"{first:%b %d, %Y} – {last:%b %d, %Y}" if first != last else f"{last:%b %d, %Y}"
        passive = mode_totals(history.get("passive", {}), days)
        train = mode_totals(history.get("train", {}), days)
        return f"{span} · {mode_phrase('Passive', *passive)} · {mode_phrase('Training', *train)}"
    day = days[index]
    span = f"{day:%A, %b %d, %Y}"
    passive = history.get("passive", {}).get(day)
    train = history.get("train", {}).get(day)
    if not passive and not train:
        return f"{span} · No scored practice"
    passive_text = mode_phrase("Passive", *(passive or (0, 0)))
    train_text = mode_phrase("Training", *(train or (0, 0)))
    return f"{span} · {passive_text} · {train_text}"


def earliest_recall_day(history):
    days = list(history.get("passive", {})) + list(history.get("train", {}))
    return min(days) if days else None


def empty_recall_message(*, error=False):
    if error:
        return LOAD_ERROR
    return None


def add_range_buttons(group, layout):
    for days, name in RANGE_CHOICES:
        button = QPushButton(name)
        button.setAutoDefault(False)
        button.setCheckable(True)
        button.setAccessibleName(name)
        button.setStyleSheet("QPushButton { padding: 5px 12px; }")
        group.addButton(button, days)
        layout.addWidget(button)
    group.button(7).setChecked(True)


def fit_dialog_to_screen(dialog, width, height, *, opening=False):
    screen = dialog.screen() or QApplication.primaryScreen()
    if screen is None:
        if opening or dialog.width() < 100:
            dialog.resize(width, height)
        return
    area = screen.availableGeometry()
    dialog.setMaximumSize(area.width(), area.height())
    if opening:
        dialog.resize(min(width, area.width()), min(height, area.height()))
        return
    if dialog.width() > area.width() or dialog.height() > area.height():
        dialog.resize(min(dialog.width(), area.width()), min(dialog.height(), area.height()))


def range_days(checked_id):
    return checked_id or None


class RecallLegend(QWidget):
    """Passive and Training keys shown above the recall chart, outside the plot."""

    def __init__(self):
        super().__init__()
        self.setAccessibleName("Recall chart legend")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        self.passive_mark = _LegendMark(square=False)
        self.train_mark = _LegendMark(square=True)
        passive = QLabel("Passive")
        training = QLabel("Training")
        layout.addWidget(self.passive_mark)
        layout.addWidget(passive)
        layout.addSpacing(8)
        layout.addWidget(self.train_mark)
        layout.addWidget(training)
        layout.addStretch()

    def paintEvent(self, event):
        self.passive_mark.update()
        self.train_mark.update()
        super().paintEvent(event)


class _LegendMark(QWidget):
    def __init__(self, square):
        super().__init__()
        self.square = square
        self.setFixedSize(14, 14)

    def paintEvent(self, event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            ink = color("chart_train" if self.square else "accent")
            painter.setPen(QPen(ink, 2))
            painter.setBrush(ink)
            if self.square:
                painter.drawRect(QRectF(2, 2, 10, 10))
            else:
                painter.drawEllipse(QPointF(7, 7), 5, 5)


class RecallChart(QWidget):
    hovered = Signal(int)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(360, CHART_MIN_HEIGHT)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAccessibleName("Recall per day")
        self.setMouseTracking(True)
        self.days = []
        self.history = {"passive": {}, "train": {}}
        self.message = None
        self.selected = None
        self.plot = QRectF()
        self.forced_left_margin = None

    def set_history(self, days, history, message=None):
        self.days = list(days)
        self.history = {
            "passive": dict(history.get("passive", {})),
            "train": dict(history.get("train", {})),
        }
        self.message = message
        self.selected = None
        self.update()

    def natural_left_margin(self, metrics=None):
        metrics = metrics or chart_metrics()
        return max(32, metrics.horizontalAdvance("100") + 12)

    def mouseMoveEvent(self, event):
        if not self.days or not self.plot.contains(event.position()):
            self.select(None)
            return
        last = len(self.days) - 1
        fraction = (event.position().x() - self.plot.left()) / max(1.0, self.plot.width())
        self.select(round(fraction * last))

    def leaveEvent(self, event):
        self.select(None)

    def select(self, index):
        if self.selected != index:
            self.selected = index
            self.hovered.emit(-1 if index is None else index)
            self.update()

    def paintEvent(self, event):
        if not self.days:
            return
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setFont(chart_font())
            self.draw_chart(painter)

    def day_x(self, plot, index):
        last = len(self.days) - 1
        return plot.left() + plot.width() * (index / last if last else 0.5)

    def value_y(self, plot, percent):
        return plot.bottom() - plot.height() * max(0.0, min(100.0, percent)) / 100.0

    def draw_chart(self, painter):
        margin = self.forced_left_margin if self.forced_left_margin is not None else self.natural_left_margin(
            painter.fontMetrics())
        top_pad = 12
        self.plot = plot = QRectF(self.rect()).adjusted(margin, top_pad, -RIGHT_MARGIN, -BOTTOM_MARGIN)
        muted = color("muted")
        divider = color("divider")
        for tick in (0, 25, 50, 75, 100):
            y = self.value_y(plot, tick)
            painter.setPen(divider)
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(muted)
            painter.drawText(QRectF(0, y - 10, margin - 10, 20),
                             Qt.AlignRight | Qt.AlignVCenter, str(tick))

        dates = [day for day in self.days]
        for index, label in axis_date_labels(dates, plot.width()):
            x = self.day_x(plot, index)
            painter.drawText(QRectF(x - 32, plot.bottom() + 9, 64, 22), Qt.AlignCenter, label)

        self.draw_series(painter, plot, "passive", color("accent"), square=False)
        self.draw_series(painter, plot, "train", color("chart_train"), square=True)
        self.draw_markers(painter, plot)

        if self.selected is not None:
            x = self.day_x(plot, self.selected)
            painter.setPen(QPen(muted, 1, Qt.DashLine))
            painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))

        if self.message:
            painter.setPen(muted)
            painter.drawText(plot.adjusted(12, 8, -12, -8),
                             Qt.AlignCenter | Qt.TextWordWrap, self.message)

    def series_points(self, mode):
        points = []
        for index, day in enumerate(self.days):
            sample = self.history.get(mode, {}).get(day)
            if sample and sample[1]:
                points.append((index, 100.0 * sample[0] / sample[1]))
        return points

    def draw_series(self, painter, plot, mode, ink, square):
        points = self.series_points(mode)
        for (left_i, left_v), (right_i, right_v) in zip(points, points[1:]):
            start = QPointF(self.day_x(plot, left_i), self.value_y(plot, left_v))
            end = QPointF(self.day_x(plot, right_i), self.value_y(plot, right_v))
            if right_i == left_i + 1:
                painter.setPen(QPen(ink, 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            else:
                faint = color("muted")
                faint.setAlpha(110)
                painter.setPen(QPen(faint, 1.5, Qt.DotLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawLine(start, end)

    def marker_radius(self, plot):
        last = max(1, len(self.days) - 1)
        spacing = plot.width() / last
        return 2.2 if spacing < 14 else 3.5

    def draw_markers(self, painter, plot):
        radius = self.marker_radius(plot)
        passive = {index: value for index, value in self.series_points("passive")}
        train = {index: value for index, value in self.series_points("train")}
        for index in sorted(set(passive) | set(train)):
            point_x = self.day_x(plot, index)
            same = index in passive and index in train and abs(passive[index] - train[index]) < 0.001
            if index in train:
                self.draw_marker(
                    painter, QPointF(point_x, self.value_y(plot, train[index])),
                    color("chart_train"), square=True, radius=radius)
            if index in passive:
                self.draw_marker(
                    painter, QPointF(point_x, self.value_y(plot, passive[index])),
                    color("accent"), square=False,
                    radius=radius + (2.2 if same else 0), hollow=same)

    def draw_marker(self, painter, point, ink, *, square, radius, hollow=False):
        painter.setPen(QPen(ink, 2))
        painter.setBrush(Qt.NoBrush if hollow else ink)
        if square:
            painter.drawRect(QRectF(point.x() - radius, point.y() - radius, radius * 2, radius * 2))
        else:
            painter.drawEllipse(point, radius, radius)
