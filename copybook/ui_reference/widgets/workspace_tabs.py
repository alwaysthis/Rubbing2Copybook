"""Round-top workspace tabs, matching x_rheed studio workspace silhouette."""
from PyQt6.QtCore import Qt,QRectF,QSize,QPointF,pyqtSignal,QTimer
from PyQt6.QtGui import QPainter,QPainterPath,QColor,QCursor,QPen
from PyQt6.QtWidgets import QTabBar,QWidget,QStackedWidget,QSizePolicy,QTabWidget,QToolButton
from .theme import DIALOG_BG,HEADER_SURFACE,PANEL_RADIUS

class TabCloseButton(QToolButton):
    def __init__(self,bar):
        super().__init__(bar); self.setFixedSize(18,18); self.setToolTip('关闭标签页'); self.setAccessibleName('关闭标签页')
        self.setCursor(Qt.CursorShape.ArrowCursor); self.setAutoRaise(True)
        self.clicked.connect(lambda:bar.close_button_clicked(self))
    def paintEvent(self,event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if self.underMouse():
                painter.setPen(Qt.PenStyle.NoPen); painter.setBrush(QColor('#ead7d5')); painter.drawRoundedRect(QRectF(self.rect()),3,3)
            painter.setPen(QPen(QColor('#42564b'),1.4))
            center=QPointF(self.rect().center())+QPointF(.5,.5)
            painter.drawLine(center+QPointF(-4,-4),center+QPointF(4,4)); painter.drawLine(center+QPointF(-4,4),center+QPointF(4,-4))

class WorkspaceTabBar(QTabBar):
    def __init__(self,parent=None):
        super().__init__(parent); self.setExpanding(False); self.setDrawBase(False); self.setMouseTracking(True)
        self.currentChanged.connect(self.place_close_buttons); self.tabMoved.connect(self.place_close_buttons)
    def setTabsClosable(self,value):
        super().setTabsClosable(value)
        if value:
            for i in range(self.count()): self.install_close_button(i)
    def tabInserted(self,index):
        super().tabInserted(index)
        if self.tabsClosable(): self.install_close_button(index)
    def install_close_button(self,index):
        if not isinstance(self.tabButton(index,QTabBar.ButtonPosition.RightSide),TabCloseButton):
            self.setTabButton(index,QTabBar.ButtonPosition.RightSide,TabCloseButton(self))
        self.place_close_buttons(); QTimer.singleShot(0,self.place_close_buttons)
    def close_button_clicked(self,button):
        for i in range(self.count()):
            if self.tabButton(i,QTabBar.ButtonPosition.RightSide) is button:
                self.tabCloseRequested.emit(i); return
    def place_close_buttons(self,*args):
        for i in range(self.count()):
            button=self.tabButton(i,QTabBar.ButtonPosition.RightSide)
            if isinstance(button,TabCloseButton):
                rect=self.tabRect(i); button.move(rect.right()-button.width()-9,rect.center().y()-button.height()//2+1); button.show(); button.raise_()
        for button in self.findChildren(QToolButton):
            if not isinstance(button,TabCloseButton): button.raise_()
    def tabLayoutChange(self):
        super().tabLayoutChange(); self.place_close_buttons()
    def resizeEvent(self,event): super().resizeEvent(event); self.place_close_buttons()
    def tabSizeHint(self,index):
        return QSize(max(64,self.fontMetrics().horizontalAdvance(self.tabText(index))+(44 if self.tabsClosable() else 24)),30)
    def mouseMoveEvent(self,event): super().mouseMoveEvent(event); self.update()
    def leaveEvent(self,event): super().leaveEvent(event); self.update()
    def paintEvent(self,event):
        self.place_close_buttons()
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.tabsClosable(): p.fillRect(self.rect(),QColor(DIALOG_BG))
        for i in range(self.count()):
            r=QRectF(self.tabRect(i)); path=QPainterPath()
            if i==self.currentIndex() and not self.tabsClosable():
                p.fillRect(r.adjusted(2,2,-2,-2),QColor(HEADER_SURFACE))
            elif i==self.currentIndex():
                radius=PANEL_RADIUS
                path.moveTo(r.left(),r.bottom()+1); path.lineTo(r.left(),r.top()+radius)
                path.arcTo(QRectF(r.left(),r.top(),2*radius,2*radius),180,-90); path.lineTo(r.right()-radius,r.top())
                path.arcTo(QRectF(r.right()-2*radius,r.top(),2*radius,2*radius),90,-90); path.lineTo(r.right(),r.bottom()+1); path.closeSubpath()
                p.fillPath(path,QColor('#ffffff'))
            elif r.contains(QPointF(self.mapFromGlobal(QCursor.pos()))):
                path.addRoundedRect(r.adjusted(2,2,-2,-2),5,5); p.fillPath(path,QColor('#f3f3f3'))
            p.setPen(QColor('#808080')); p.drawText(r.adjusted(10 if self.tabsClosable() else 0,0,-34 if self.tabsClosable() else 0,0),Qt.AlignmentFlag.AlignCenter,self.tabText(i))


class StructureTabs(QTabWidget):
    def paintEvent(self,event):
        super().paintEvent(event)
        painter=QPainter(self); painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        height=self.tabBar().height() if self.count() else 30
        path=QPainterPath(); path.addRoundedRect(QRectF(0,0,self.width(),height+PANEL_RADIUS),PANEL_RADIUS,PANEL_RADIUS)
        painter.setClipRect(0,0,self.width(),height); painter.fillPath(path,QColor("#e0e6e2"))
