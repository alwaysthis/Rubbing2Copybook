import base64
from collections import deque
from io import BytesIO
from math import hypot, cos, sin, radians, ceil
from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, QSize
from PyQt6.QtGui import QKeySequence, QShortcut, QPolygonF, QColor, QPainter, QPen
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                             QSpinBox, QToolButton, QMenu, QSizePolicy, QSlider, QLineEdit, QMessageBox, QStyleOptionSlider, QStyle, QProgressDialog)
from .icons import icon
from .ocr import RecognitionJob, executable
from .ui_reference.widgets.theme import apply_menu_theme
from .qt_canvas import RubbingCanvas, Messages, pixmap
from PIL import Image, ImageDraw


def render_region(source, box, threshold, polygons, speck_size, angle, trim):
    crop = source.crop(box).convert('L')
    alpha = crop.point(lambda v: max(0, round((v-threshold)*255/(255-threshold))))
    draw = ImageDraw.Draw(alpha)
    for polygon in polygons:
        draw.polygon([(x-box[0], y-box[1]) for x,y in polygon], fill=0)
    if speck_size:
        width, height = alpha.size
        pixels = bytearray(alpha.tobytes())
        visited = bytearray(len(pixels))
        for start, value in enumerate(pixels):
            if not value or visited[start]:
                continue
            queue = deque([start])
            visited[start] = 1
            small = []
            while queue:
                index = queue.popleft()
                if len(small) <= speck_size:
                    small.append(index)
                y, x = divmod(index, width)
                for ny in range(max(0,y-1), min(height,y+2)):
                    for nx in range(max(0,x-1), min(width,x+2)):
                        n = ny*width+nx
                        if pixels[n] and not visited[n]:
                            visited[n] = 1
                            queue.append(n)
            if len(small) <= speck_size:
                for index in small:
                    pixels[index] = 0
        alpha = Image.frombytes('L', alpha.size, bytes(pixels))
    alpha = alpha.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    if trim and alpha.getbbox():
        alpha = alpha.crop(alpha.getbbox())
    result = Image.new('RGBA', alpha.size)
    result.putalpha(alpha)
    return result


class RotationSlider(QSlider):
    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setFixedHeight(30)
        self.setStyleSheet('QSlider::groove:horizontal {height:1px;background:transparent;}'
                           'QSlider::sub-page:horizontal {background:transparent;}'
                           'QSlider::handle:horizontal {width:8px;margin:-8px 0;'
                           'background:#526b5f;border:0;border-radius:3px;}')

    def paintEvent(self,event):
        super().paintEvent(event)
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        handle = self.style().subControlRect(QStyle.ComplexControl.CC_Slider,option,
                                             QStyle.SubControl.SC_SliderHandle,self)
        half = handle.width()/2
        with QPainter(self) as painter:
            painter.setPen(QPen(QColor('#99aaa0'),1))
            for tick in range(25):
                x = half+(self.width()-2*half)*tick/24
                length = 7 if tick%6==0 else 4
                if not handle.left() <= x <= handle.right():
                    painter.drawLine(QPointF(x,self.height()/2-length),QPointF(x,self.height()/2+length))


class RegionEditor:
    def __init__(self, root, source, item, apply, *, position=0, count=1, load=None, is_saved=None):
        self.position,self.count,self.load = position,count,load
        self.is_saved = is_saved or (lambda item: bool(item.get('processed_png')))
        self.navigation_buttons = []
        self.source = None
        self.mode = 'pointer'
        self.selected = ()
        self.drag = None
        self.past, self.future = [], []
        self.window = QDialog(root)
        self.window.setWindowTitle("后处理字例")
        self.window.resize(920,600)
        self.messages = Messages(self.window)
        layout = QVBoxLayout(self.window)
        strip = QHBoxLayout()
        layout.addLayout(strip)
        self.undo_button = self.tool(strip,'undo','撤销',self.undo)
        self.redo_button = self.tool(strip,'redo','重做',self.redo)
        self.mode_button = QToolButton()
        self.mode_button.setIcon(icon('pointer'))
        self.mode_button.setToolTip('选择鼠标工具')
        self.mode_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.mode_button)
        apply_menu_theme(menu)
        for key,title in (('pointer','普通鼠标'),('rectangle','矩形框选'),('lasso','套索选择')):
            menu.addAction(icon(key),title,lambda checked=False,key=key:self.set_mode(key))
        self.mode_button.setMenu(menu)
        strip.addWidget(self.mode_button)
        self.delete_button = self.tool(strip,'delete','删除选区',self.remove_selection)
        self.save_status = QLabel()
        strip.addWidget(self.save_status)
        strip.addStretch()
        recognize_button = QPushButton('识别释文')
        recognize_button.clicked.connect(self.recognize_text)
        strip.addWidget(recognize_button)
        strip.addWidget(QLabel('释文'))
        self.text = QLineEdit(item.get('text',''))
        self.text.setFixedWidth(72)
        self.text.setReadOnly(True)
        strip.addWidget(self.text)
        edit_text = QPushButton('设定')
        edit_text.clicked.connect(self.edit_text)
        strip.addWidget(edit_text)
        body = QHBoxLayout()
        layout.addLayout(body,1)
        self.original = RubbingCanvas()
        self.preview = RubbingCanvas()
        for title, view in (('原拓片',self.original),('处理后',self.preview)):
            column = QVBoxLayout()
            column.addWidget(QLabel(title))
            view.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
            if view is self.original:
                from .app import PageArrow
                row = QHBoxLayout()
                for i, direction in enumerate((-1,1)):
                    if i:
                        row.addWidget(view,1)
                    button = PageArrow(direction, '上一个字例' if direction == -1 else '下一个字例')
                    self.navigation_buttons.append(button)
                    button.clicked.connect(lambda checked=False,direction=direction:self.navigate(direction))
                    row.addWidget(button)
                column.addLayout(row,1)
            else:
                column.addWidget(view,1)
                self.rotation = RotationSlider()
                self.rotation.setRange(-180,180)
                self.rotation.setTickInterval(15)
                self.rotation.setToolTip('拖动刻度尺旋转字形')
                self.rotation.valueChanged.connect(self.rotate)
                column.addWidget(self.rotation)
            body.addLayout(column,1)
        for event,callback in (('<ButtonPress-1>',self.begin),('<B1-Motion>',self.trace),
                               ('<ButtonRelease-1>',self.finish),('<Motion>',self.hover)):
            self.original.bind(event,callback)
        for event,callback in (('<ButtonPress-1>',self.begin_removal),
                               ('<B1-Motion>',self.trace_removal),
                               ('<ButtonRelease-1>',self.finish_removal)):
            self.preview.bind(event,callback)
        self.preview.bind('<RightClick>',self.context_menu)
        self.threshold = QSpinBox()
        self.threshold.setRange(0,254)
        self.threshold.setToolTip('拓片比此值暗的像素变透明。值越高，背景去得越多，也可能使浅笔画变淡。')
        self.speck = QSpinBox()
        self.speck.setRange(0,999999)
        footer = QHBoxLayout()
        layout.addLayout(footer)
        for text,control in (('透明阈值',self.threshold),('去污面积',self.speck)):
            footer.addWidget(QLabel(text))
            footer.addWidget(control)
            control.valueChanged.connect(self.changed_parameter)
        footer.addStretch()
        self.angle_label = QLabel()
        footer.addWidget(self.angle_label)
        for title,callback in (('应用并保存',lambda:self.commit()),('取消',self.window.reject)):
            button = QPushButton(title)
            button.setAutoDefault(False)
            button.clicked.connect(callback)
            footer.addWidget(button)
        self.shortcuts = []
        for key, callback in ((QKeySequence.StandardKey.Undo,self.undo),
                              (QKeySequence.StandardKey.Redo,self.redo),
                              (QKeySequence.StandardKey.Delete,self.remove_selection)):
            shortcut = QShortcut(QKeySequence(key),self.window)
            shortcut.activated.connect(callback)
            self.shortcuts.append(shortcut)
        self.timer = QTimer(self.window)
        self.timer.setSingleShot(True)
        self.timer.setInterval(45)
        self.timer.timeout.connect(self.refresh_preview)
        self.load_entry(source,item,apply)
        QTimer.singleShot(0,self.fit_region)
        self.window.exec()
        self.timer.stop()

    def load_entry(self, source, item, apply):
        self.timer.stop()
        changed_source = source is not self.source
        self.source,self.item,self.apply = source,item,apply
        settings = item.get('processing',{})
        x1,y1,x2,y2 = item['box']
        l,t,r,b = settings.get('margins',[0]*4)
        box = (max(0,x1-l),max(0,y1-t),min(source.width,x2+r),min(source.height,y2+b))
        polygons = tuple(tuple(map(tuple,polygon)) for polygon in settings.get('polygons',[]))
        self.drag,self.selected,self.points = None,(),[]
        self.past.clear()
        self.future.clear()
        self.text.setText(item.get('text',''))
        self.text.setReadOnly(True)
        self.original.reset_view(source.width,source.height)
        if changed_source:
            self.original.delete('all')
            image = source.copy()
            image.thumbnail((3000,3000))
            self.original.append('source','scaled_image',
                                 (QRectF(0,0,source.width,source.height),pixmap(image)))
        self.restore((box,settings.get('angle',0),polygons,
                      settings.get('threshold',110),settings.get('speck_size',0)))
        self.initial_state = self.state()
        self.initial_text = self.text.text()
        self.update_save_status()
        self.fit_region()
        self.timer.stop()
        self.refresh_preview()
        self.navigation_buttons[0].setEnabled(self.position > 0)
        self.navigation_buttons[1].setEnabled(self.position+1 < self.count)

    def tool(self, layout, key, title, callback):
        button = QToolButton()
        button.setIcon(icon(key))
        button.setIconSize(QSize(18,18))
        button.setFixedSize(30,28)
        button.setToolTip(title)
        button.setAccessibleName(title)
        button.clicked.connect(callback)
        layout.addWidget(button)
        return button

    def fit_region(self):
        view = self.original
        left,top,right,bottom = self.box
        desired = min(view.width()/max(1,(right-left)*1.75),
                      view.height()/max(1,(bottom-top)*1.85))
        view.zoom = 1
        view.pan = QPointF()
        view.zoom = desired/view.scale()
        center = QPointF((left+right)/2,(top+bottom)/2)
        view.pan += QPointF(view.width()/2,view.height()/2)-(view.origin()+center*view.scale())
        self.draw_guides()

    def state(self):
        return self.box,self.angle,self.polygons,self.threshold.value(),self.speck.value()

    def remember(self, before):
        if before != self.state():
            self.past.append(before)
            self.future.clear()
            self.committed_draft = self.state()
        self.update_tools()

    def restore(self, state):
        self.box,self.angle,self.polygons,threshold,speck = state
        self.rotation.blockSignals(True)
        self.rotation.setValue(round(self.angle))
        self.rotation.blockSignals(False)
        for control, value in ((self.threshold,threshold),(self.speck,speck)):
            control.blockSignals(True)
            control.setValue(value)
            control.blockSignals(False)
        self.committed_draft = self.state()
        self.redraw()

    def changed_parameter(self):
        self.remember(self.committed_draft)
        self.redraw()

    def undo(self):
        if self.past and self.drag is None:
            self.future.append(self.state())
            self.restore(self.past.pop())

    def redo(self):
        if self.future and self.drag is None:
            self.past.append(self.state())
            self.restore(self.future.pop())

    def set_mode(self, mode):
        self.mode = mode
        self.points = []
        self.mode_button.setIcon(icon(mode))
        self.preview.configure('arrow' if mode == 'pointer' else 'crosshair')
        self.selected = ()
        self.redraw()

    def update_tools(self):
        self.undo_button.setEnabled(bool(self.past))
        self.redo_button.setEnabled(bool(self.future))
        self.delete_button.setEnabled(bool(self.selected))

    def recognize_text(self):
        program = executable()
        if not program:
            self.messages.showinfo('缺少 OCR 引擎','请安装 Tesseract 及繁体中文语言包 chi_tra。')
            return
        progress = QProgressDialog('正在识别当前字例…','取消',0,0,self.window)
        progress.setWindowTitle('识别释文')
        progress.setMinimumDuration(0)
        job = RecognitionJob(program,self.source,[self.box],self.window)
        progress.canceled.connect(job.requestInterruption)
        job.finished.connect(progress.accept)
        job.start()
        result = progress.exec()
        if not result:
            job.requestInterruption()
        job.wait()
        error = job.error
        values = job.results
        job.deleteLater()
        if not result:
            return
        if error:
            self.messages.showerror('识别失败',error)
        elif not values or not values[0]:
            self.messages.showinfo('未识别出文字','请核对裁剪框后重试，或点「设定」填写原字。')
        else:
            self.text.setText(values[0])
            self.edit_text()

    def update_save_status(self):
        saved = self.is_saved(self.item)
        self.save_status.setText('已保存为字例' if saved else '尚未保存为字例')
        self.save_status.setStyleSheet('color:#28664d;' if saved else 'color:#765d42;')

    def edit_text(self):
        self.text.setReadOnly(False)
        self.text.setFocus()
        self.text.selectAll()

    def rotate(self,value):
        before = self.state()
        self.angle = value
        self.selected = ()
        self.remember(before)
        self.redraw()

    def navigate(self,step):
        target = self.position+step
        if self.load is None or not 0 <= target < self.count:
            return
        dirty = self.state()!=self.initial_state or self.text.text().strip()!=self.initial_text
        if dirty:
            response = QMessageBox.question(self.window,'未应用的修改','切换字例前要应用并保存吗？',
                        QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)
            if response == QMessageBox.StandardButton.Cancel:
                return
            if response == QMessageBox.StandardButton.Save and not self.commit():
                return
        entry = self.load(target)
        if entry is not None:
            self.position = target
            self.load_entry(*entry)

    def map_preview(self,x,y,inverse=False):
        cx,cy = (self.box[0]+self.box[2])/2,(self.box[1]+self.box[3])/2
        mid = self.preview_extent/2
        angle = radians(self.angle if inverse else -self.angle)
        dx,dy = (x-mid,y-mid) if inverse else (x-cx,y-cy)
        ox,oy = (cx,cy) if inverse else (mid,mid)
        return (ox+dx*cos(angle)-dy*sin(angle),oy+dx*sin(angle)+dy*cos(angle))

    def begin_removal(self,event):
        if self.mode == 'pointer' or not (0 <= event.x <= self.preview_extent and 0 <= event.y <= self.preview_extent):
            return
        self.points = [(event.x,event.y)]
        self.selected = ()
        self.draw_preview_selection()

    def trace_removal(self,event):
        if self.mode == 'pointer' or not getattr(self,'points',None):
            return
        x,y = (max(0,min(self.preview_extent,value)) for value in (event.x,event.y))
        sx,sy = self.points[0]
        if self.mode=='rectangle':
            polygon = ((sx,sy),(x,sy),(x,y),(sx,y)) if abs(x-sx)>1 and abs(y-sy)>1 else ()
        else:
            self.points.append((x,y))
            polygon = self.points if len(self.points)>2 else ()
        self.selected = tuple(self.map_preview(px,py,True) for px,py in polygon)
        self.draw_preview_selection()
        self.update_tools()

    def finish_removal(self,event):
        self.trace_removal(event)
        self.points = []

    def draw_preview_selection(self):
        self.preview.delete('selection')
        if self.selected:
            outline = QPolygonF([QPointF(*self.map_preview(x,y)) for x,y in self.selected])
            self.preview.append('selection','polygon',(outline,'#d58426'))

    def hit(self, x, y):
        tol = 7/self.original.scale()
        x1,y1,x2,y2 = self.box
        if not (x1-tol <= x <= x2+tol and y1-tol <= y <= y2+tol):
            return ''
        hor = ('w' if abs(x-x1) <= abs(x-x2) else 'e') if min(abs(x-x1),abs(x-x2))<=tol else ''
        ver = ('n' if abs(y-y1) <= abs(y-y2) else 's') if min(abs(y-y1),abs(y-y2))<=tol else ''
        return ver+hor or 'move'

    def hover(self,event):
        cursors = {'w':'horizontal','e':'horizontal','n':'vertical','s':'vertical',
                   'nw':'size_nw_se','se':'size_nw_se','ne':'size_ne_sw','sw':'size_ne_sw',
                   'move':'size_all','rotate':'crosshair'}
        self.original.configure(cursors.get(self.hit(event.x,event.y),'arrow'))
        self.draw_guides()

    def begin(self,event):
        point = (event.x,event.y)
        action = self.hit(*point)
        if action:
            self.drag = (action,point,self.state())

    def trace(self,event):
        if not self.drag:
            return
        action,(sx,sy),state = self.drag
        x,y = max(0,min(self.source.width,event.x)),max(0,min(self.source.height,event.y))
        left,top,right,bottom = state[0]
        if action=='move':
            dx = max(-left,min(self.source.width-right,x-sx))
            dy = max(-top,min(self.source.height-bottom,y-sy))
            self.box = tuple(map(round,(left+dx,top+dy,right+dx,bottom+dy)))
        else:
            self.box = tuple(map(round,(min(x,right-2) if 'w' in action else left,
                                       min(y,bottom-2) if 'n' in action else top,
                                       max(x,left+2) if 'e' in action else right,
                                       max(y,top+2) if 's' in action else bottom)))
        self.redraw()

    def finish(self,event):
        if self.drag:
            self.trace(event)
            before = self.drag[2]
            self.drag = None
            self.remember(before)

    def context_menu(self,pos):
        menu = QMenu(self.window)
        apply_menu_theme(menu)
        delete = menu.addAction(icon('delete'),'删除选区',self.remove_selection)
        delete.setEnabled(bool(self.selected))
        menu.exec(self.preview.mapToGlobal(pos))

    def remove_selection(self):
        if self.selected:
            before = self.state()
            self.polygons += (self.selected,)
            self.selected = ()
            self.remember(before)
            self.redraw()

    def draw_guides(self):
        view = self.original
        view.delete('guides')
        x1,y1,x2,y2 = self.box
        view.create_rectangle(x1,y1,x2,y2,'#79dad0',2,tags='guides')
        size = 3/view.scale()
        for x,y in ((x1,y1),(x2,y1),(x1,y2),(x2,y2)):
            view.create_rectangle(x-size,y-size,x+size,y+size,'#79dad0',1,tags='guides',fill='#79dad0')
        if self.angle:
            cx,cy=(x1+x2)/2,(y1+y2)/2
            angle=radians(self.angle)
            corners = []
            for x,y in ((x1,y1),(x2,y1),(x2,y2),(x1,y2)):
                dx,dy=x-cx,y-cy
                corners.append(QPointF(cx+dx*cos(angle)-dy*sin(angle),cy+dx*sin(angle)+dy*cos(angle)))
            view.append('guides','polygon',(QPolygonF(corners),'#ff9933'))

    def redraw(self):
        self.draw_guides()
        self.update_tools()
        if not self.timer.isActive():
            self.timer.start()

    def refresh_preview(self):
        raw = render_region(self.source,self.box,self.threshold.value(),self.polygons,
                            self.speck.value(),0,False)
        self.preview_extent = max(2, ceil(hypot(*raw.size)))
        square = Image.new('RGBA',(self.preview_extent,self.preview_extent))
        square.paste(raw,((square.width-raw.width)//2,(square.height-raw.height)//2))
        rotated = square.rotate(self.angle,Image.Resampling.BICUBIC)
        extent = rotated.getbbox()
        self.result = rotated.crop(extent) if extent else rotated
        thumb = rotated.copy()
        thumb.thumbnail((600,600),Image.Resampling.LANCZOS)
        self.preview.delete('all')
        self.preview.reset_view(self.preview_extent,self.preview_extent)
        self.preview.append('', 'scaled_image', (QRectF(0,0,self.preview_extent,self.preview_extent),pixmap(thumb)))
        self.preview.create_rectangle(0,0,self.preview_extent,self.preview_extent,'#a4b5ab',1,tags='paper')
        if extent:
            self.preview.create_rectangle(*extent,'#6e9b87',1,tags='glyph-edge')
        self.draw_preview_selection()
        self.angle_label.setText(f'{self.angle:g}°')
        self.update_tools()

    def commit(self):
        text = self.text.text().strip()
        if len(text)!=1:
            self.messages.showerror('请设定释文','请输入一个原字。',parent=self.window)
            return False
        self.refresh_preview()
        if not self.result.getbbox():
            self.messages.showerror('没有可保存的字形','请检查裁剪范围或降低透明阈值。',parent=self.window)
            return False
        x1,y1,x2,y2 = self.item['box']
        l,t,r,b = self.box
        settings = dict(margins=[x1-l,y1-t,r-x2,b-y2],threshold=self.threshold.value(),
                        polygons=self.polygons,speck_size=self.speck.value(),angle=self.angle,trim=True)
        buffer = BytesIO()
        self.result.save(buffer,format='PNG')
        self.apply(settings,base64.b64encode(buffer.getvalue()).decode('ascii'),text)
        self.initial_state = self.state()
        self.initial_text = text
        self.text.setReadOnly(True)
        self.update_save_status()
        return True
