"""Fixed bordered panes and an empty-workspace brand surface."""
from PyQt6.QtCore import Qt,QEvent,QRectF,QByteArray
from PyQt6.QtGui import QPainter,QPen,QColor,QFont
from PyQt6.QtWidgets import QWidget,QFrame,QVBoxLayout
from PyQt6.QtSvg import QSvgRenderer
from pathlib import Path
from .theme import PANEL_RADIUS


PANEL_FLOOR='#FAFAFD'
PANEL_EDGE='#9eafa5'

class PanelOutline(QWidget):
    def __init__(self,host):
        super().__init__(host)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAutoFillBackground(False)
    def paintEvent(self,event):
        painter=QPainter(self); painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(PANEL_EDGE),.7)); painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.75,.75,-.75,-.75),PANEL_RADIUS,PANEL_RADIUS)

class PanelFrame(QFrame):
    """Painted rounded panel with inset children; no clipping or window masks."""
    def __init__(self,content,name):
        super().__init__(); self.setObjectName(name)
        layout=QVBoxLayout(self); layout.setContentsMargins(*((1,1,1,5) if name=='workPanel' else (5,5,5,5))); layout.setSpacing(0); layout.addWidget(content)
        self.outline=PanelOutline(self)
    def paintEvent(self,event):
        painter=QPainter(self); painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(),QColor(PANEL_FLOOR))
        painter.setPen(Qt.PenStyle.NoPen); painter.setBrush(QColor('#ffffff'))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.75,.75,-.75,-.75),PANEL_RADIUS,PANEL_RADIUS)
    def sync_outline(self):
        self.outline.setGeometry(self.rect()); self.outline.raise_(); self.outline.update()
    def resizeEvent(self,event): super().resizeEvent(event); self.sync_outline()
    def showEvent(self,event): super().showEvent(event); self.sync_outline()


def framed_panel(content,name):
    return PanelFrame(content,name)
