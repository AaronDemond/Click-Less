from __future__ import annotations
from PySide6.QtCore import Qt, QRectF, QSize, Signal, QSignalBlocker
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QLinearGradient, QFont
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                              QStyledItemDelegate, QStyle, QFrame, QComboBox, QCheckBox)
from .windows import key_labels
from .theme import mapped

_QColor=QColor
def QColor(value):
    return _QColor(mapped(value))

ORANGE = "#ff9100"
PATHS = {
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
    "bolt": '<path fill="#ff9100" stroke="none" d="M13 1 4 16h8l-3 11L25 11h-9L22 1Z"/>',
    "check": '<path d="m5 14 6 6L24 6"/>',
    "muted": '<path d="M3 11h5l6-5v16l-6-5H3ZM19 10l7 8M26 10l-7 8"/>',
}

def icon(name, color="#f5f5f5", size=28):
    color=mapped(color)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 28 28" fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{PATHS[name]}</svg>'
    pix = QPixmap(size*2,size*2)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    pix.setDevicePixelRatio(2)
    return QIcon(pix)


class PriorityPicker(QComboBox):
    def __init__(self, shortcut):
        super().__init__()
        self.setAccessibleName(f"Priority for {shortcut.action}")
        self.setToolTip("Higher priorities appear more often in automatic practice and Train. 10 is highest.")
        self.addItems([str(value) for value in range(1, 11)])
        self.setCurrentText(str(shortcut.priority))
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, event):
        # Scrolling the table should never change a saved priority.
        event.ignore()


def icon_button(name, tooltip, color="#f5f5f5", size=28):
    button = QPushButton()
    button.setObjectName("iconButton")
    button.setIcon(icon(name,color,size))
    button.setIconSize(QSize(size,size))
    button.setFixedSize(size+14,size+14)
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


class KeyCaps(QWidget):
    clicked = Signal()
    def __init__(self, keys=(), parent=None, capture=False):
        super().__init__(parent)
        self.keys = keys
        self.capture = capture
        self.recording = False
        self.setMinimumHeight(38)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        if capture:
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
            painter.setPen(QPen(QColor(ORANGE if self.hasFocus() or self.recording else "#697078"),1.6))
            gradient = QLinearGradient(0,0,0,self.height())
            gradient.setColorAt(0,QColor("#14191c")); gradient.setColorAt(1,QColor("#090d10"))
            painter.setBrush(gradient)
            painter.drawRoundedRect(QRectF(1,1,self.width()-2,self.height()-2),8,8)
        if self.recording or not self.keys:
            painter.setPen(QColor(ORANGE if self.recording else "#a9b2bc"))
            painter.drawText(self.rect(),Qt.AlignCenter,"Press keys…" if self.recording else "Click to record shortcut")
            return
        font = QFont("Segoe UI"); font.setPixelSize(15 if self.capture else 14)
        painter.setFont(font)
        labels = key_labels(self.keys)
        sequence = self.keys and self.keys[0] == -1
        widths = [max(34,painter.fontMetrics().horizontalAdvance(label)+18) for label in labels]
        total = sum(widths)+(12 if sequence else 24)*(len(widths)-1)
        scale = min(1,(self.width()-12)/max(1,total))
        painter.translate(self.width()/2 if self.capture else 4,self.height()/2)
        painter.scale(scale,scale)
        x = -total/2 if self.capture else 0
        for i,(label,width) in enumerate(zip(labels,widths)):
            gradient = QLinearGradient(0,-15,0,15)
            gradient.setColorAt(0,QColor("#30363a")); gradient.setColorAt(.35,QColor("#1c2125")); gradient.setColorAt(1,QColor("#101416"))
            painter.setBrush(gradient); painter.setPen(QPen(QColor("#777f85"),1))
            painter.drawRoundedRect(QRectF(x,-15,width,30),6,6)
            painter.setPen(QColor("#f5f5f5")); painter.drawText(QRectF(x,-16,width,30),Qt.AlignCenter,label)
            x += width
            if i < len(labels)-1:
                if sequence:
                    x += 12
                else:
                    painter.drawText(QRectF(x,-16,24,30),Qt.AlignCenter,"+"); x +=24


class ShortcutDelegate(QStyledItemDelegate):
    """Recycle persistent editors as rows enter and leave the viewport."""
    columns=(0,1,5,6,9,7,8)
    actions={9:("chart","Show usage for"), 7:("pencil","Edit"), 8:("trash","Delete")}

    def __init__(self,window):
        super().__init__(window.table)
        self.window=window
        self.available={column:[] for column in self.columns}

    def createEditor(self,parent,option,index):
        column=index.column()
        pool=self.available[column]
        if pool:
            widget=pool.pop()
        elif column in (0,6):
            widget=QWidget(parent)
            layout=QHBoxLayout(widget)
            layout.setContentsMargins(0,0,0,0)
            layout.setAlignment(Qt.AlignCenter)
            check=QCheckBox()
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
            widget=icon_button(self.actions[column][0],"",size=23 if column==8 else 22)
            widget.setMinimumWidth(0)
            widget.setParent(parent)
            callback={9:self.window.open_usage, 7:self.window.open_editor, 8:self.window.delete}[column]
            widget.clicked.connect(lambda:callback(widget.sid))
        widget.control_column=column
        return widget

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
            check.setToolTip("Reference only. Edit to allow practice." if s.reference_only else
                             "Enable practice for this shortcut" if column==0 else
                             "Include in Favorites only when enabled")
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
        widget.hide()
        self.available[column].append(widget)

    def eventFilter(self,widget,event):
        # These controls save on their own signals, without Qt editing the text cells.
        return False


class AppDelegate(QStyledItemDelegate):
    def paint(self,painter,option,index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        rect = option.rect.adjusted(0,1,-3,-1)
        if option.state & QStyle.State_Selected:
            gradient = QLinearGradient(rect.topLeft(),rect.topRight())
            gradient.setColorAt(0,QColor("#663000")); gradient.setColorAt(1,QColor("#482203"))
            painter.setBrush(gradient); painter.setPen(QPen(QColor("#c46c00"),1))
            painter.drawRoundedRect(rect.adjusted(1,1,-1,-1),7,7)
        elif option.state & QStyle.State_MouseOver:
            painter.fillRect(rect,QColor("#191f23"))
        app_icon = index.data(Qt.DecorationRole)
        if app_icon:
            app_icon.paint(painter,rect.x()+14,rect.y()+5,30,30)
        painter.setFont(option.font)
        painter.setPen(QColor("#f2f3f5"))
        name = index.data(Qt.DisplayRole)
        count = str(index.data(Qt.UserRole+1) or 0)
        available = rect.width()-95
        painter.drawText(rect.adjusted(64,0,-36,0),Qt.AlignVCenter,
                         painter.fontMetrics().elidedText(name,Qt.ElideRight,available))
        painter.setPen(QColor("#b6bec9"))
        painter.drawText(rect.adjusted(0,0,-12,0),Qt.AlignRight|Qt.AlignVCenter,count)
        painter.restore()
    def sizeHint(self,option,index):
        return QSize(0,40)


STYLE = '''
QWidget { color: #f4f4f5; font-family: 'Segoe UI'; font-size:15px; }
QWidget#window { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0c1013,stop:0.5 #090d10,stop:1 #0e1317); }
QFrame#panel { border: 1px solid #41494e; border-radius: 11px; background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #101518,stop:0.5 #0b0f12,stop:1 #101518); }
QFrame#titlebar { border-bottom: 1px solid #42484c; }
QLabel { background: transparent; border: none; }
QLabel#heading { font-size:19px; font-weight: 600; }
QLabel#mutedText { color: #aab5c4; }
QLabel#error { color: #ffb454; font-size:10px; }
QLineEdit, QComboBox, QDoubleSpinBox { border: 1px solid #697078; border-radius: 8px; padding: 9px 16px; min-height: 27px; background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #1d2226,stop:1 #15191c); selection-background-color: #995000; }
QLineEdit:focus,QComboBox:focus,QDoubleSpinBox:focus { border: 1px solid #ff9100; }
QComboBox::drop-down { border:none; width:30px; }
PriorityPicker { margin:4px 8px; min-height:0; padding:0 7px; border-radius:5px; }
PriorityPicker::drop-down { width:23px; }
PriorityPicker:hover { border-color:#ff9100; }
QComboBox QAbstractItemView { background:#171d21; border:1px solid #59626a; selection-background-color:#70400f; padding:4px; }
QPushButton { border: 1px solid #727a81; border-radius: 8px; padding: 9px 18px; background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #242a2e,stop:1 #191e22); }
QPushButton:hover { border-color: #ff9100; background: #332414; }
QPushButton:pressed { background: #472a0a; }
QPushButton#primary { background: #ff9100; color: #070a0c; border: 1px solid #ffaa20; font-weight:600; }
QPushButton#primary:hover { background: #ffab2f; }
QPushButton#add { border: 2px solid #ffad00; background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #984400,stop:0.5 #6d2b00,stop:1 #9b4300); font-size:16px; padding:5px 16px; }
QPushButton#iconButton { background:transparent; border:none; padding:0; }
QPushButton#iconButton:hover { background:#47301a; border-radius:5px; }
QListWidget { background:transparent; border:none; outline:none; }
QListWidget::item { border:none; }
QTreeWidget { background:#101619; border:1px solid #30373c; border-radius:8px; outline:none; }
QTreeWidget::item { border-bottom:1px solid #272e33; }
QTreeWidget::item:hover { background:#1b252d; }
QTreeWidget::item:selected { background:#293946; color:#f4f4f5; }
QHeaderView { background:transparent; }
QHeaderView::section { background:#101619; color:#f4f4f5; border:none; border-bottom:1px solid #41484d; font-size:15px; font-weight:600; height:40px; }
QScrollBar:vertical { border:none; width:8px; background:#12191d; margin:3px 0; }
QScrollBar::handle:vertical { background:#4b5258; min-height:40px; border-radius:4px; }
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0; }
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical { background:none; }
QCheckBox { spacing:14px; background:transparent; }
QCheckBox::indicator { width:21px; height:21px; border:1px solid #c5c9cc; border-radius:4px; background:#0c1114; }
QCheckBox::indicator:checked { background:#ff9100; border:2px solid #ffb33b; }
QCheckBox::indicator:hover { border-color:#ff9100; }
QCheckBox::indicator:disabled { border-color:#464d51; background:#171b1e; }
PriorityPicker:disabled { color:#777f85; border-color:#464d51; }
QToolTip { color:#f5f5f5; background:#242b30; border:1px solid #606971; padding:7px; font-size:10px; }
QMenu { background:#161c20; border:1px solid #525a61; padding:5px; }
QMenu::item { padding:9px 24px; }
QMenu::item:selected { background:#70400f; }
QMessageBox { background:#12181c; }
QSizeGrip { width:12px; height:12px; }
'''

from pathlib import Path
_assets = Path(__file__).with_name("assets").as_posix()
STYLE += f"""
QComboBox::down-arrow {{ image:url({_assets}/down.svg); width:14px; height:9px; }}
QDoubleSpinBox::up-button {{ subcontrol-origin:border; subcontrol-position:top right; width:27px; border:none; margin-top:8px; margin-right:38px; }}
QDoubleSpinBox::down-button {{ subcontrol-origin:border; subcontrol-position:bottom right; width:27px; border:none; margin-bottom:8px; margin-right:38px; }}
QDoubleSpinBox::up-arrow {{ image:url({_assets}/up.svg); width:12px; height:8px; }}
QDoubleSpinBox::down-arrow {{ image:url({_assets}/down.svg); width:12px; height:8px; }}
QCheckBox::indicator:checked {{ image:url({_assets}/check.svg); }}
"""
