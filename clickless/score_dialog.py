"""Overall Passive and Train recall scores in one two-column popup."""
from PySide6.QtCore import QEvent, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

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
        self.resize(560, 340)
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
        layout.addLayout(columns, 1)

        self.range_bar = ScoreRangeBar()
        layout.addWidget(self.range_bar)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addStretch()
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.accept)
        footer.addWidget(self.close_button)
        layout.addLayout(footer)
        self.refresh()

    def add_column(self, columns, title):
        panel = QFrame()
        panel.setObjectName("panel")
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
        column.addStretch()
        column.addWidget(heading)
        column.addWidget(value)
        column.addStretch()
        columns.addWidget(panel, 1)
        return panel, heading, value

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
        passive = self.store.recall_score("passive")
        train = self.store.recall_score("train")
        self.show_score(self.passive_value, *passive)
        self.show_score(self.train_value, *train)
        self.range_bar.set_scores(
            None if not passive[1] else 100.0 * passive[0] / passive[1],
            None if not train[1] else 100.0 * train[0] / train[1])

    def show_score(self, label, successes, attempts):
        text = format_recall_score(successes, attempts)
        label.setText(text)
        if not attempts:
            label.setStyleSheet(f"font-size: 42px; font-weight: 700; color: {color('muted').name()};")
            return
        percent = 100.0 * successes / attempts
        label.setStyleSheet(
            f"font-size: 42px; font-weight: 700; color: {score_rating_color(percent)};")
