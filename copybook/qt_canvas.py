from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import QColor, QPainter, QPen, QPolygonF, QPixmap
from PyQt6.QtWidgets import QWidget
from PIL.ImageQt import ImageQt
from types import SimpleNamespace


def pixmap(image):
    return QPixmap.fromImage(ImageQt(image).copy())


class Canvas(QWidget):
    def __init__(self, width, height, background):
        super().__init__()
        self.setMinimumSize(width, height)
        self.setMouseTracking(True)
        self.background = QColor(background)
        self.commands = []
        self.handlers = {}

    def bind(self, event, handler):
        self.handlers[event] = handler

    def dispatch(self, event, action):
        if action in self.handlers:
            p = event.position()
            self.handlers[action](SimpleNamespace(x=round(p.x()), y=round(p.y())))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dispatch(event, '<ButtonPress-1>')

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dispatch(event, '<ButtonRelease-1>')

    def mouseMoveEvent(self, event):
        action = '<B1-Motion>' if event.buttons() & Qt.MouseButton.LeftButton else '<Motion>'
        self.dispatch(event, action)

    def configure(self, cursor):
        shapes = {'size_nw_se': 'SizeFDiagCursor', 'size_ne_sw': 'SizeBDiagCursor',
                  'size_all': 'SizeAllCursor', 'horizontal': 'SizeHorCursor',
                  'vertical': 'SizeVerCursor', 'crosshair': 'CrossCursor', 'arrow': 'ArrowCursor'}
        self.setCursor(getattr(Qt.CursorShape, shapes[cursor]))

    def delete(self, tag):
        self.commands = [] if tag == 'all' else [c for c in self.commands if c[0] != tag]
        self.update()

    def tag_raise(self, tag):
        self.commands.sort(key=lambda c: c[0] == tag)
        self.update()

    def append(self, tag, kind, data):
        self.commands.append((tag, kind, data))
        self.update()

    def create_image(self, x, y, anchor, image):
        self.append('', 'image', (x, y, image))

    def create_rectangle(self, x1, y1, x2, y2, outline, width=1, tags='', fill=''):
        self.append(tags, 'rectangle', (QRectF(x1,y1,x2-x1,y2-y1), outline, width, fill))

    def create_polygon(self, points, fill, outline):
        self.append('', 'polygon', (QPolygonF([QPointF(x,y) for x,y in points]), outline))

    def create_line(self, x1, y1, x2, y2, fill):
        self.append('', 'line', (QPointF(x1,y1), QPointF(x2,y2), fill))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.background)
        self.draw_commands(painter)

    def draw_commands(self, painter):
        for _, kind, data in self.commands:
            if kind == 'image':
                painter.drawPixmap(*data)
            elif kind == 'scaled_image':
                rect, image = data
                painter.drawPixmap(rect, image, QRectF(image.rect()))
            elif kind == 'rectangle':
                rect, outline, width, fill = data
                pen = QPen(QColor(outline), width)
                pen.setCosmetic(True)
                painter.setPen(pen)
                if fill:
                    painter.fillRect(rect, QColor(fill))
                painter.drawRect(rect)
            elif kind == 'polygon':
                polygon, outline = data
                painter.setPen(QColor(outline))
                painter.drawPolygon(polygon)
            elif kind == 'line':
                start, end, color = data
                painter.setPen(QColor(color))
                painter.drawLine(start,end)


class RubbingCanvas(Canvas):
    def __init__(self):
        super().__init__(300, 320, '#ffffff')
        self.labels = []
        self.saved_marks = []
        self.reset_view(0, 0)

    def reset_view(self, width, height):
        self.image_width, self.image_height = width, height
        self.zoom = 1
        self.pan = QPointF()
        self.pan_anchor = None
        self.update()

    def scale(self):
        if not self.image_width or not self.image_height:
            return 1
        return self.zoom * min(self.width()/self.image_width,
                               self.height()/self.image_height)

    def origin(self):
        scale = self.scale()
        return QPointF((self.width()-self.image_width*scale)/2,
                       (self.height()-self.image_height*scale)/2) + self.pan

    def image_point(self, point):
        return (point-self.origin()) / self.scale()

    def dispatch(self, event, action):
        if action in self.handlers:
            point = self.image_point(event.position())
            self.handlers[action](SimpleNamespace(x=point.x(), y=point.y()))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.background)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.save()
        painter.translate(self.origin())
        painter.scale(self.scale(), self.scale())
        self.draw_commands(painter)
        painter.restore()
        for x,y in self.saved_marks:
            anchor = self.origin()+QPointF(x,y)*self.scale()
            center = anchor+QPointF(-7,7)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor('#28664d'))
            painter.drawEllipse(center,6,6)
            pen = QPen(QColor('white'),1.3)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(center+QPointF(-3,0),center+QPointF(-1,2))
            painter.drawLine(center+QPointF(-1,2),center+QPointF(3,-2))
        for x,y,text in self.labels:
            point = self.origin()+QPointF(x,y)*self.scale()
            rect = QRectF(point.x()+2,point.y()+2,22,20)
            painter.fillRect(rect,QColor('#deeee1'))
            painter.setPen(QColor('#23482f'))
            painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,text)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton and self.image_width:
            self.pan_anchor = event.position()
            self.pan_start = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.pan_anchor is not None:
            self.pan += event.position()-self.pan_anchor
            self.pan_anchor = event.position()
            self.update()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            clicked = self.pan_anchor is not None and (event.position()-self.pan_start).manhattanLength() < 4
            self.pan_anchor = None
            self.dispatch(event, '<Motion>')
            if clicked and '<RightClick>' in self.handlers:
                self.handlers['<RightClick>'](event.position().toPoint())
        else:
            super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        if not self.image_width:
            event.ignore()
            return
        point = event.position()
        anchor = self.image_point(point)
        self.zoom = max(.2, min(12, self.zoom * 1.2 ** (event.angleDelta().y()/120)))
        self.pan += point - (self.origin()+anchor*self.scale())
        self.update()
        self.dispatch(event, '<Motion>')
        event.accept()


class Messages:
    def __init__(self, parent):
        self.parent = parent

    def showerror(self, title, text, parent=None):
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.critical(parent or self.parent,title,text)

    def showinfo(self, title, text):
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.information(self.parent,title,text)

    def showwarning(self, title, text):
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.warning(self.parent,title,text)

    def askyesno(self, title, text):
        from PyQt6.QtWidgets import QMessageBox
        return QMessageBox.question(self.parent,title,text) == QMessageBox.StandardButton.Yes
