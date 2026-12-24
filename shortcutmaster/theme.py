"""Shared colors for stylesheets and custom-painted controls."""
import re
from PySide6.QtCore import QObject, QEvent
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget

DEFAULTS={"Background":"#101619", "Text":"#f4f4f5", "Accent":"#ff9100", "Borders":"#697078"}
colors={}

def mapped(value):
    color=QColor(value)
    if not colors or not color.isValid():
        return value
    hue,saturation,lightness,_=color.getHslF()
    role="Accent" if saturation>.45 else "Text" if lightness>.6 else "Borders" if lightness>.25 else "Background"
    chosen=colors.get(role,DEFAULTS[role])
    if chosen==DEFAULTS[role]:
        return value
    target=QColor(chosen)
    if role=="Background":
        target=target.lighter(110) if lightness>.09 else target.darker(110)
    return target.name()

def stylesheet(text):
    return re.sub(r"#[0-9a-fA-F]{6}\b",lambda match:mapped(match[0]),text)

class Theme(QObject):
    def __init__(self,app,base):
        super().__init__(app)
        self.app=app
        self.base=base
        self.busy=False
        app.installEventFilter(self)

    def style_widget(self,widget):
        if not isinstance(widget,QWidget):
            return
        current=widget.styleSheet()
        previous=widget.property("_theme_output")
        original=widget.property("_theme_original")
        if original is None or current!=previous:
            original=current
            widget.setProperty("_theme_original",original)
        output=stylesheet(original)
        widget.setProperty("_theme_output",output)
        if current!=output:
            widget.setStyleSheet(output)
        widget.update()

    def apply(self,values):
        colors.clear()
        colors.update({k:v for k,v in values.items() if k in DEFAULTS and QColor(v).isValid()})
        self.busy=True
        try:
            self.app.setStyleSheet(stylesheet(self.base))
            from PySide6.QtGui import QPalette
            palette=self.app.palette()
            for role,key in ((QPalette.Window,"Background"),(QPalette.Base,"Background"),
                             (QPalette.WindowText,"Text"),(QPalette.Text,"Text"),
                             (QPalette.ButtonText,"Text"),(QPalette.Highlight,"Accent")):
                palette.setColor(role,QColor(colors.get(key,DEFAULTS[key])))
            self.app.setPalette(palette)
            for widget in self.app.allWidgets():
                self.style_widget(widget)
        finally:
            self.busy=False

    def eventFilter(self,obj,event):
        if not self.busy and event.type() in (QEvent.Polish,QEvent.StyleChange):
            self.busy=True
            try:
                self.style_widget(obj)
            finally:
                self.busy=False
        return False
