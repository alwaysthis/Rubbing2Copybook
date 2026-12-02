from pathlib import Path
import sys
from PyQt6.QtCore import Qt, QSize, QEvent, QByteArray, QLineF, QRectF, pyqtSignal, QObject
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QHBoxLayout, QToolButton, QWidget, QDialog, QFileDialog
from .ui_reference.widgets.theme import TITLE_BAR_HEIGHT, window_control_css


def copybook_mark(size, device_scale=1):
    pixels = round(size * device_scale)
    mark = QPixmap(pixels, pixels)
    mark.setDevicePixelRatio(device_scale)
    mark.fill(Qt.GlobalColor.transparent)
    painter = QPainter(mark)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    edge = size * .06
    span = size - 2 * edge
    painter.setPen(QPen(QColor('#c2cec6'), 1))
    painter.drawRect(QRectF(edge, edge, span, span))
    painter.setPen(QPen(QColor('#c2cec6'), 1, Qt.PenStyle.DashLine))
    for x1,y1,x2,y2 in ((0,.5,1,.5),(.5,0,.5,1),(0,0,1,1),(0,1,1,0)):
        painter.drawLine(QLineF(edge+x1*span, edge+y1*span,
                               edge+x2*span, edge+y2*span))
    renderer = QSvgRenderer(str(Path(__file__).parent / 'assets' / 'welcome-tuo.svg'))
    bounds = renderer.viewBoxF()
    if renderer.isValid() and not bounds.isEmpty():
        scale = size * .82 / max(bounds.width(), bounds.height())
        width, height = bounds.width()*scale, bounds.height()*scale
        renderer.render(painter, QRectF((size-width)/2, (size-height)/2, width, height))
    painter.end()
    return mark


def brush_icon():
    markup = (Path(__file__).parent / 'assets' / 'brush.svg').read_bytes()
    renderer = QSvgRenderer(QByteArray(markup))
    icon = QIcon()
    for size in (16,24,32,48,64,128):
        mark = QPixmap(size,size)
        mark.fill(Qt.GlobalColor.transparent)
        painter = QPainter(mark)
        renderer.render(painter)
        painter.end()
        icon.addPixmap(mark)
    return icon


def window_icon(key):
    paths = {
        'minimize': '<path d="M5 16h14"/>',
        'maximize': '<rect x="5" y="5" width="14" height="14"/>',
        'restore': '<path d="M9 8V4h11v11h-4"/><rect x="4" y="9" width="11" height="11"/>',
        'close': '<path d="m6 6 12 12M18 6 6 18"/>',
    }
    markup = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
              '<g fill="none" stroke="#42564b" stroke-width="1.7" stroke-linecap="round">'
              + paths[key] + '</g></svg>')
    mark = QPixmap(32,32)
    mark.fill(Qt.GlobalColor.transparent)
    painter = QPainter(mark)
    QSvgRenderer(QByteArray(markup.encode())).render(painter)
    painter.end()
    return QIcon(mark)


class LightDialogTitles(QObject):
    def eventFilter(self, widget, event):
        if (sys.platform == 'win32' and event.type() == QEvent.Type.Show
                and isinstance(widget, QDialog) and not isinstance(widget, QFileDialog)):
            self.apply(widget)
        return False

    @staticmethod
    def apply(widget):
        import ctypes
        from ctypes import wintypes

        setter = ctypes.windll.dwmapi.DwmSetWindowAttribute
        setter.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
        setter.restype = ctypes.c_long
        handle = int(widget.winId())
        for attribute, value in ((20, 0), (35, 0xE2EAE5), (36, 0x2F3529)):
            color = wintypes.DWORD(value)
            setter(handle, attribute, ctypes.byref(color), ctypes.sizeof(color))


class WindowSurface(QWidget):
    """Paint the main shell and its chrome on the same transparent surface."""
    def __init__(self):
        super().__init__()
        self.edge_to_edge = False
        self.title_height = TITLE_BAR_HEIGHT
        self.status_height = 22

    def set_edge_to_edge(self, value):
        self.edge_to_edge = value
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.edge_to_edge:
            painter.fillRect(self.rect(), QColor('#FAFAFD'))
            painter.fillRect(0, 0, self.width(), self.title_height, QColor('#FAFAFD'))
            painter.fillRect(0, self.height()-self.status_height,
                             self.width(), self.status_height, QColor('#e0e6e2'))
            return

        left, top = .5, .5
        right, bottom = self.width()-.5, self.height()-.5
        radius = 10
        rect = QRectF(left, top, right-left, bottom-top)
        body = QPainterPath()
        body.addRoundedRect(rect, radius, radius)
        painter.fillPath(body, QColor('#FAFAFD'))
        band_bottom = self.title_height + self.layout().contentsMargins().top()
        top_band = QPainterPath()
        top_band.moveTo(left, band_bottom)
        top_band.lineTo(left, top+radius)
        top_band.arcTo(QRectF(left, top, 2*radius, 2*radius), 180, -90)
        top_band.lineTo(right-radius, top)
        top_band.arcTo(QRectF(right-2*radius, top, 2*radius, 2*radius), 90, -90)
        top_band.lineTo(right, band_bottom)
        top_band.closeSubpath()
        painter.fillPath(top_band, QColor('#FAFAFD'))
        lower = self.height()-self.status_height
        bottom_band = QPainterPath()
        bottom_band.moveTo(left, lower)
        bottom_band.lineTo(right, lower)
        bottom_band.lineTo(right, bottom-radius)
        bottom_band.arcTo(QRectF(right-2*radius, bottom-2*radius, 2*radius, 2*radius), 0, -90)
        bottom_band.lineTo(left+radius, bottom)
        bottom_band.arcTo(QRectF(left, bottom-2*radius, 2*radius, 2*radius), 270, -90)
        bottom_band.closeSubpath()
        painter.fillPath(bottom_band, QColor('#e0e6e2'))
        painter.setPen(QPen(QColor('#aebdb4'), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(body)


class TitleBar(QWidget):
    edge_to_edge_changed = pyqtSignal(bool)

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setObjectName('copybookTitleBar')
        self.setFixedHeight(TITLE_BAR_HEIGHT)
        self.layout = QHBoxLayout(self)
        self.layout.setContentsMargins(6, 0, 0, 0)
        self.layout.setSpacing(0)
        icon = brush_icon()
        window.setWindowIcon(icon)
        logo = QToolButton()
        logo.setIcon(icon)
        logo.setToolTip('拓字成帖')
        logo.setStyleSheet('QToolButton {border:0;background:transparent;}')
        self.layout.addWidget(logo)

    def finish(self, menu):
        menu.hide()
        for action in menu.actions():
            button = QToolButton()
            button.setText(action.text())
            button.setMenu(action.menu())
            button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            button.setFixedSize(52, TITLE_BAR_HEIGHT)
            button.setStyleSheet(
                'QToolButton {padding:0;border:0;border-radius:0;background:transparent;}'
                'QToolButton:hover,QToolButton:pressed {background:#e0e8e3;}'
                'QToolButton::menu-indicator {image:none;}'
            )
            self.layout.addWidget(button)
            self.window.addActions(action.menu().actions())
        self.layout.addStretch()
        self.control('minimize', '最小化', self.window.showMinimized)
        self.maximize = self.control('maximize', '最大化或还原', self.toggle_maximized)
        self.control('close', '关闭', self.window.close, close=True)
        self.window.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.WindowStateChange:
            edge_to_edge = self.window.isMaximized() or self.window.isFullScreen()
            self.maximize.setIcon(window_icon('restore' if edge_to_edge else 'maximize'))
            self.edge_to_edge_changed.emit(edge_to_edge)
        return super().eventFilter(watched, event)

    def control(self, key, tooltip, callback, close=False):
        button = QToolButton()
        button.setIcon(window_icon(key))
        button.setIconSize(QSize(15, 15))
        button.setToolTip(tooltip)
        button.setFixedSize(42, TITLE_BAR_HEIGHT)
        button.setStyleSheet(window_control_css(close))
        button.clicked.connect(callback)
        self.layout.addWidget(button)
        return button

    def toggle_maximized(self):
        if self.window.isMaximized() or self.window.isFullScreen():
            self.window.showNormal()
        else:
            self.window.showMaximized()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.window.windowHandle()
            if handle:
                handle.startSystemMove()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_maximized()
