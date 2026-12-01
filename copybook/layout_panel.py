from collections import Counter
from random import Random
from unicodedata import category
from copy import deepcopy
from PyQt6.QtCore import Qt, QRectF, QLineF, QPointF
from PyQt6.QtGui import QColor, QFontDatabase, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import (QWidget,QHBoxLayout,QFormLayout,QLabel,QComboBox,QSpinBox,
    QDoubleSpinBox,QPlainTextEdit,QPushButton,QScrollArea,QVBoxLayout,QToolButton,
    QFrame,QMenu,QCheckBox,QColorDialog)
from .page_render import paginate, glyph_rect, ink, paint_text
from .ui_reference.widgets.theme import apply_menu_theme

PAPERS = {'A4': (210, 297), 'A5': (148, 210), 'B5': (176, 250), 'Letter': (215.9, 279.4)}


def positions(s):
    width, height = PAPERS[s['paper']]
    if s['landscape']:
        width, height = height, width
    size, margin = s['cell_mm'], s['margin']
    dx, dy = size+s['gap_x'], size+s['gap_y']
    across = int((width-2*margin+s['gap_x']) // dx)
    down = int((height-2*margin+s['gap_y']) // dy)
    count = s['columns']
    if s['vertical'] and across >= 1 and 1 <= count <= down:
        boxes = [(width-margin-size-x*dx, margin+y*dy)
                 for x in range(across) for y in range(count)]
    elif not s['vertical'] and down >= 1 and 1 <= count <= across:
        boxes = [(margin+x*dx, margin+y*dy) for y in range(down) for x in range(count)]
    else:
        raise ValueError('当前纸张、页边距及字格无法容纳所设字数。')
    return width, height, boxes


def grid_lines(grid):
    if grid >= 2:
        yield .5, 0, .5, 1
        yield 0, .5, 1, .5
    if grid == 3:
        yield 0, 0, 1, 1
        yield 1, 0, 0, 1



def button(layout,text,action):
    result=QPushButton(text)
    result.clicked.connect(action)
    layout.addWidget(result)
    return result


def alignment_icon(mode):
    from PyQt6.QtGui import QIcon, QPixmap
    mark=QPixmap(20,20)
    mark.fill(Qt.GlobalColor.transparent)
    with QPainter(mark) as painter:
        painter.setPen(QPen(QColor('#42564b'),1.3))
        for row,width in enumerate((14,8,14,8)):
            x={'left':3,'center':(20-width)/2,'right':17-width}[mode]
            y=5+row*3
            painter.drawLine(QLineF(x,y,x+width,y))
    return QIcon(mark)


class Fold(QWidget):
    def __init__(self,title):
        super().__init__()
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        head=QHBoxLayout()
        head.addWidget(QLabel(title))
        line=QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet('color:#cbd2cf;')
        head.addWidget(line,1)
        toggle=QToolButton()
        toggle.setCheckable(True)
        toggle.setChecked(True)
        toggle.setArrowType(Qt.ArrowType.DownArrow)
        toggle.setAccessibleName(title)
        head.addWidget(toggle)
        layout.addLayout(head)
        self.body=QWidget()
        self.form=QFormLayout(self.body)
        self.form.setContentsMargins(1,2,1,5)
        layout.addWidget(self.body)
        toggle.toggled.connect(self.body.setVisible)
        toggle.toggled.connect(lambda value:toggle.setArrowType(
            Qt.ArrowType.DownArrow if value else Qt.ArrowType.RightArrow))


class LayoutPage(QWidget):
    def __init__(self,export,glyph,examples,works):
        super().__init__()
        self.glyph,self.examples,self.works=glyph,examples,works
        self.fields,self.defaults={},{}
        self.selected=set()
        self.context=None
        self.objects=[]
        self.formats={}
        self.decorations={}
        self.breaks=[]
        self.overrides={}
        self.setStyleSheet('QWidget#layoutPage {background:white;}')
        self.setObjectName('layoutPage')
        outer=QHBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        work=QVBoxLayout()
        work.setContentsMargins(0,0,0,0)
        work.setSpacing(0)
        outer.addLayout(work,1)
        tools=QHBoxLayout()
        work.addLayout(tools)
        tools.addStretch()
        self.previous=button(tools,'‹',lambda:self.page.stepBy(-1))
        self.page=QSpinBox()
        self.page.setRange(1,1)
        self.page.setMaximumWidth(73)
        tools.addWidget(self.page)
        self.total=QLabel('/ 1')
        tools.addWidget(self.total)
        self.next=button(tools,'›',lambda:self.page.stepBy(1))
        insert=QToolButton()
        insert.setText('插入')
        insert.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu=QMenu(insert)
        apply_menu_theme(menu)
        for label,kind in (('分页符','break'),('矩形','rectangle'),('椭圆','ellipse'),
                           ('文本框','text'),('页眉','header'),('页脚','footer'),('页码','number')):
            menu.addAction(label,lambda checked=False,kind=kind:self.insert(kind))
        insert.setMenu(menu)
        tools.addWidget(insert)
        tools.addStretch()
        self.preview=Preview(self)
        work.addWidget(self.preview,1)
        aside=QScrollArea()
        aside.setWidgetResizable(True)
        aside.setFixedWidth(330)
        aside.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        outer.addWidget(aside)
        sidebar=QWidget()
        aside.setWidget(sidebar)
        self.sections=QVBoxLayout(sidebar)
        self.sections.setContentsMargins(10,8,10,8)
        self.page_setup=Fold('页面设置')
        self.content_setup=Fold('内容设置')
        self.properties=Fold('属性')
        for section in (self.page_setup,self.content_setup,self.properties):
            self.sections.addWidget(section)
        self.sections.addStretch()
        self.properties.hide()
        self.combo(self.page_setup,'paper','纸张',PAPERS,'A4')
        self.combo(self.page_setup,'landscape','纸张方向',('纵向','横向'),0)
        self.number(self.page_setup,'margin','页边距（毫米）',0,50,12,True)
        self.content=QPlainTextEdit()
        self.content.setPlaceholderText('输入练习文字')
        self.content.setFixedHeight(100)
        self.content_setup.form.addRow(self.content)
        self.fallback_font=QCheckBox('未匹配的字用系统字体')
        self.ignore_punctuation=QCheckBox('忽略标点符号')
        self.skip_unmatched=QCheckBox('跳过未匹配的字')
        self.skip_unmatched.setToolTip('字库中没有匹配字例的字不占字格。')
        self.skip_unmatched.toggled.connect(lambda checked:self.fallback_font.setEnabled(not checked))
        for option in (self.fallback_font,self.skip_unmatched,self.ignore_punctuation):
            self.content_setup.form.addRow(option)
            option.toggled.connect(self.content_changed)
        self.combo(self.content_setup,'vertical','书写方向',('横排','竖排（从右向左）'),0)
        self.combo(self.content_setup,'grid','字格',('无格','方框','田字格','米字格'),1)
        self.number(self.content_setup,'cell_mm','字格（毫米）',5,60,12,True)
        self.number(self.content_setup,'columns','每行／列字数',1,60,12)
        self.number(self.content_setup,'scale','字形比例（%）',10,150,88)
        self.number(self.content_setup,'gap_x','水平间距（毫米）',0,30,0,True)
        self.number(self.content_setup,'gap_y','垂直间距（毫米）',0,30,0,True)
        self.priority=QComboBox()
        self.content_setup.form.addRow('优先作品',self.priority)
        self.priority.currentTextChanged.connect(self.preview.update)
        self.example_policy=QComboBox()
        for label,value in (('使用第一个','first'),('随机选择','random'),('轮换使用','cycle')):
            self.example_policy.addItem(label,value)
        self.example_policy.setToolTip('有优先作品时先从该作品选。轮换会尽量用到每个可选字例。')
        self.content_setup.form.addRow('多字例时',self.example_policy)
        self.example_policy.currentIndexChanged.connect(self.preview.update)
        self.ink_color='#b4b4b4'
        self.grid_color='#bbc4bf'
        for label,attribute in (('字色','ink_color'),('字格颜色','grid_color')):
            control=QPushButton('选择颜色')
            control.clicked.connect(lambda checked=False,attribute=attribute:self.choose_global_color(attribute))
            self.content_setup.form.addRow(label,control)
        export_button=QPushButton('导出描红 PDF')
        export_button.clicked.connect(export)
        self.content_setup.form.addRow(export_button)
        self.content.textChanged.connect(self.content_changed)
        self.page.valueChanged.connect(self.page_changed)
        self.load({})

    def combo(self,section,key,label,options,default):
        field=QComboBox()
        field.addItems(options)
        section.form.addRow(label,field)
        self.fields[key],self.defaults[key]=field,default
        field.currentIndexChanged.connect(self.refresh)

    def number(self,section,key,label,low,high,default,decimal=False):
        field=QDoubleSpinBox() if decimal else QSpinBox()
        field.setRange(low,high)
        section.form.addRow(label,field)
        self.fields[key],self.defaults[key]=field,default
        field.valueChanged.connect(self.refresh)

    def sync_works(self):
        current=self.priority.currentData()
        self.priority.blockSignals(True)
        self.priority.clear()
        self.priority.addItem('无优先作品','')
        for name in self.works():
            self.priority.addItem(name,name)
        if current and self.priority.findData(current)<0:
            self.priority.addItem(current,current)
        self.priority.setCurrentIndex(max(0,self.priority.findData(current)))
        self.priority.blockSignals(False)
        self.preview.update()

    def choose_global_color(self,key):
        value=QColorDialog.getColor(QColor(getattr(self,key)),self)
        if value.isValid():
            setattr(self,key,value.name())
            self.preview.update()

    def settings(self):
        options={}
        for key,field in self.fields.items():
            options[key]=(field.currentText() if key=='paper' else field.currentIndex()
                          if isinstance(field,QComboBox) else field.value())
        return dict(options,text=self.content.toPlainText(),overrides=self.overrides,
                    formats=self.formats,objects=self.objects,decorations=self.decorations,
                    breaks=self.breaks,ink_color=self.ink_color,grid_color=self.grid_color,
                    priority=self.priority.currentData() or '',
                    example_policy=self.example_policy.currentData(),
                    fallback_font=self.fallback_font.isChecked(),
                    skip_unmatched=self.skip_unmatched.isChecked(),
                    ignore_punctuation=self.ignore_punctuation.isChecked())

    def load(self,s):
        self.overrides=deepcopy(s.get('overrides',{}))
        self.formats=deepcopy(s.get('formats',{}))
        self.objects=deepcopy(s.get('objects',[]))
        self.decorations=deepcopy(s.get('decorations',{}))
        self.breaks=list(s.get('breaks',[]))
        self.ink_color=s.get('ink_color','#b4b4b4')
        self.grid_color=s.get('grid_color','#bbc4bf')
        self.sync_works()
        priority=s.get('priority','')
        if priority and self.priority.findData(priority)<0:
            self.priority.addItem(priority,priority)
        self.priority.setCurrentIndex(max(0,self.priority.findData(priority)))
        for key,field in self.fields.items():
            field.blockSignals(True)
            value=s.get(key,self.defaults[key])
            if key=='paper': field.setCurrentText(value)
            elif isinstance(field,QComboBox): field.setCurrentIndex(value)
            else: field.setValue(float(value) if isinstance(field,QDoubleSpinBox) else int(value))
            field.blockSignals(False)
        self.example_policy.setCurrentIndex(max(0,self.example_policy.findData(s.get('example_policy','first'))))
        self.fallback_font.setChecked(bool(s.get('fallback_font',False)))
        self.ignore_punctuation.setChecked(bool(s.get('ignore_punctuation',False)))
        self.skip_unmatched.setChecked(bool(s.get('skip_unmatched',False)))
        self.content.setPlainText(s.get('text',''))
        self.page.setValue(1)
        self.page_changed()
        self.refresh()

    def chars(self, text=None):
        if text is None:
            text = self.content.toPlainText()
        skip_punctuation = self.ignore_punctuation.isChecked()
        chars = [char for char in text if not char.isspace()
                 and not (skip_punctuation and category(char).startswith('P'))]
        if self.skip_unmatched.isChecked():
            available = {char for char in set(chars) if self.glyph(char,'','')}
            return [char for char in chars if char in available]
        return chars

    def design(self):
        s=self.settings()
        width,height,boxes=positions(s)
        pages=paginate(self.chars(s['text']),len(boxes),set(self.breaks))
        count=max((item['page']+1 for item in self.objects),default=1)
        pages.extend([] for _ in range(max(0,count-len(pages))))
        return s,width,height,boxes,pages

    def content_changed(self):
        self.select(set())
        self.refresh()

    def refresh(self):
        try:
            count=len(self.design()[-1])
        except ValueError:
            count=1
        self.page.setMaximum(count)
        self.total.setText(f'/ {count}')
        self.previous.setEnabled(self.page.value()>1)
        self.next.setEnabled(self.page.value()<count)
        self.preview.update()

    def page_changed(self):
        self.select(set())
        self.refresh()

    def select(self,keys,context=None):
        if self.selected==keys and self.context==context:
            return
        self.selected,self.context=keys,context
        self.build_properties()
        self.preview.update()

    def insert(self,kind):
        if kind=='break':
            if self.selected:
                index=max(map(int,self.selected))
            else:
                cursor=self.content.textCursor()
                cursor.movePosition(cursor.MoveOperation.Start,cursor.MoveMode.KeepAnchor)
                index=len(self.chars(cursor.selectedText()))
            if 0<index<=len(self.chars()) and index not in self.breaks:
                self.breaks.append(index)
            self.refresh()
        elif kind in ('header','footer','number'):
            if kind=='number':
                self.decorations.setdefault('footer',{})['number']=True
                kind='footer'
            self.decorations.setdefault(kind,{})
            self.select(set(),kind)
        else:
            self.insert_object(kind)

    def insert_object(self,kind):
        try:
            _,width,height,_,_=self.design()
        except ValueError:
            return
        item=dict(kind=kind,page=self.page.value()-1,x=width*.28,y=height*.35,
                  w=width*.44,h=height*.16,text='',font='Microsoft YaHei')
        self.objects.append(item)
        self.select(set(),len(self.objects)-1)
        self.refresh()

    def prop_values(self):
        if self.selected:
            key=min(self.selected,key=int)
            props=self.formats.get(key,{})
            return props,self.chars()[int(key)-1] if int(key)<=len(self.chars()) else ''
        if isinstance(self.context,int):
            return self.objects[self.context],''
        if self.context:
            return self.decorations.setdefault(self.context,{}),''
        return {},''

    def update_property(self,key,value):
        if self.selected:
            for index in self.selected:
                self.formats.setdefault(index,{})[key]=value
        else:
            self.prop_values()[0][key]=value
        self.preview.update()

    def build_properties(self):
        active=bool(self.selected) or self.context is not None
        self.page_setup.setVisible(not active)
        self.content_setup.setVisible(not active)
        self.properties.setVisible(active)
        form=self.properties.form
        while form.rowCount(): form.removeRow(0)
        if not active:
            return
        props,char=self.prop_values()
        kind='glyph' if self.selected else self.objects[self.context]['kind'] if isinstance(self.context,int) else self.context
        form.addRow(QLabel({'glyph':'字设置','header':'页眉设置','footer':'页脚设置',
                            'text':'文本框设置'}.get(kind,'形状设置')))
        def number(label,key,value,low,high):
            control=QDoubleSpinBox()
            control.setRange(low,high)
            control.setValue(value)
            control.valueChanged.connect(lambda val:self.update_property(key,val))
            form.addRow(label,control)
        def checkbox(label,key,value=False,refresh=False):
            control=QCheckBox(label)
            control.setChecked(value)
            def change(checked):
                self.update_property(key,checked)
                if refresh: self.build_properties()
            control.toggled.connect(change)
            form.addRow(control)
        def text_box(label,key):
            control=QPlainTextEdit(props.get(key,''))
            control.setFixedHeight(78)
            control.textChanged.connect(lambda:self.update_property(key,control.toPlainText()))
            form.addRow(label,control)
        color=QPushButton('选择颜色')
        def choose():
            value=QColorDialog.getColor(QColor(props.get('color',self.ink_color if kind=='glyph' else '#26352f')),self)
            if value.isValid(): self.update_property('color',value.name())
        color.clicked.connect(choose)
        form.addRow(color)
        if kind=='glyph':
            if len(self.selected)==1:
                choice=QComboBox()
                choice.addItem('按作品优先顺序匹配','')
                for key,label in self.examples(char):
                    choice.addItem(label,key)
                choice.setCurrentIndex(max(0,choice.findData(props.get('example',''))))
                choice.currentIndexChanged.connect(lambda _:self.update_property('example',choice.currentData()))
                form.addRow('字例',choice)
            key=min(self.selected,key=int)
            number('字形比例（%）','scale',props.get('scale',self.overrides.get(key,self.fields['scale'].value())),10,250)
        if kind in ('text','header','footer'):
            text_box('文字','text')
            fonts=QComboBox()
            fonts.addItems(['字库',*QFontDatabase.families()])
            fonts.setCurrentText(props.get('font','Microsoft YaHei'))
            fonts.currentTextChanged.connect(lambda value:self.update_property('font',value))
            form.addRow('字体',fonts)
            number('字号（磅）','size',props.get('size',12),4,144)
            number('字间距（毫米）','spacing',props.get('spacing',0),-2,10)
            number('额外行距（毫米）','line_spacing',props.get('line_spacing',0),-2,15)
            checkbox('斜体','italic',props.get('italic',False))
            checkbox('下划线','underline',props.get('underline',False))
        if kind in ('header','footer'):
            checkbox('奇偶页不同','different',props.get('different',False),True)
            checkbox('显示页码','number',props.get('number',False))
            if props.get('different'):
                text_box('偶数页','even')
        if kind in ('text','glyph','header','footer'):
            checkbox('加粗','bold',props.get('bold',False))
            align=QHBoxLayout()
            for label,value in (('左对齐','left'),('居中','center'),('右对齐','right')):
                item=QToolButton()
                item.setIcon(alignment_icon(value))
                item.setToolTip(label)
                item.setAccessibleName(label)
                item.clicked.connect(lambda checked=False,value=value:self.update_property('align',value))
                align.addWidget(item)
            form.addRow('对齐',align)
        if isinstance(self.context,int):
            remove=QPushButton('删除对象')
            def delete():
                del self.objects[self.context]
                self.select(set())
                self.refresh()
            remove.clicked.connect(delete)
            form.addRow(remove)
        done=QPushButton('返回页面和内容设置')
        done.clicked.connect(lambda:self.select(set()))
        form.addRow(done)

    def page_elements(self,design,page):
        s,_,_,boxes,pages=design
        policy=s.get('example_policy','first')
        seen=Counter(char for previous in pages[:page] for _,char in previous) if policy=='cycle' else Counter()
        choices={}
        for (key,char),(x,y) in zip(pages[page],boxes):
            cell=QRectF(x,y,s['cell_mm'],s['cell_mm'])
            props=self.formats.get(key,{})
            preferred=props.get('example','')
            if not preferred and policy in ('cycle','random'):
                if char not in choices:
                    choices[char]=[example for example,_ in self.examples(char,s['priority'])]
                available=choices[char]
                if available:
                    if policy=='cycle':
                        preferred=available[seen[char]%len(available)]
                    else:
                        preferred=Random(f'{char}:{key}').choice(available)
            seen[char]+=1
            graphic=self.glyph(char,preferred,s['priority'])
            yield key,char,cell,props,graphic,glyph_rect(cell,graphic,props,self.overrides.get(key,s['scale']))

    def paint_page(self,painter,design,page,editing=False):
        s,width,height,_,_=design
        paper=QRectF(0,0,width,height)
        painter.fillRect(paper,QColor('white'))
        painter.save()
        painter.setClipRect(paper)
        for key,char,cell,props,graphic,rect in self.page_elements(design,page):
            if s['grid']:
                painter.setPen(QPen(QColor(s['grid_color']),.16))
                painter.drawRect(cell)
                for ax,ay,bx,by in grid_lines(s['grid']):
                    size=cell.width()
                    painter.drawLine(QLineF(cell.x()+ax*size,cell.y()+ay*size,
                                            cell.x()+bx*size,cell.y()+by*size))
            if graphic:
                ink(painter,rect,graphic,props.get('color',s['ink_color']),props.get('bold',False))
            elif s['fallback_font']:
                color=props.get('color',s['ink_color'])
                paint_text(painter,rect,dict(text=char,size=rect.width()*2.2,
                                            color=color,align='center',bold=props.get('bold',False)))
            elif editing:
                paint_text(painter,cell,dict(text=char,size=cell.width()*1.7,color='#ab7367',align='center'))
            if editing and key in self.selected:
                painter.setPen(QPen(QColor('#0078d4'),.45))
                painter.drawRect(rect)
                painter.fillRect(QRectF(rect.right()-1,rect.bottom()-1,2,2),QColor('#0078d4'))
        for i,item in enumerate(self.objects):
            if item['page']!=page: continue
            rect=QRectF(item['x'],item['y'],item['w'],item['h'])
            painter.setPen(QPen(QColor(item.get('color','#526b5f')),.35))
            if item['kind']=='rectangle': painter.drawRect(rect)
            elif item['kind']=='ellipse': painter.drawEllipse(rect)
            else:
                painter.save()
                painter.setClipRect(rect,Qt.ClipOperation.IntersectClip)
                paint_text(painter,rect,item,self.glyph,s['priority'])
                painter.restore()
            if editing and self.context==i:
                painter.setPen(QPen(QColor('#0078d4'),.45))
                painter.drawRect(rect)
        for key in ('header','footer'):
            if key not in self.decorations: continue
            props=self.decorations[key]
            margin=s['margin']
            height_mm=max(5,margin-3)
            top=2 if key=='header' else height-height_mm-2
            text=props.get('even','') if props.get('different') and page%2 else props.get('text','')
            if props.get('number'):
                text=(text+'  ' if text else '')+str(page+1)
            paint_text(painter,QRectF(margin,top,width-2*margin,height_mm),
                       {**props,'text':text,'align':props.get('align','center')},self.glyph,s['priority'])
        if editing:
            margin=s['margin']
            for x in (margin,width-margin):
                for y in (margin,height-margin):
                    painter.fillRect(QRectF(x-1.6,y-1.6,3.2,3.2),QColor('#aab7b0'))
        painter.restore()
class Preview(QWidget):
    def __init__(self,panel):
        super().__init__()
        self.panel=panel
        self.setMinimumSize(250,280)
        self.setMouseTracking(True)
        self.zoom=1
        self.offset=QPointF()
        self.drag=None
        self.marquee=None

    def view(self,design):
        _,width,height,_,_=design
        factor=min(self.width()/width,self.height()/height)*self.zoom
        origin=QPointF((self.width()-width*factor)/2,(self.height()-height*factor)/2)+self.offset
        return factor,origin

    def wheelEvent(self,event):
        try:
            design=self.panel.design()
        except ValueError:
            return
        old,origin=self.view(design)
        self.zoom=max(.45,min(5,self.zoom*1.15**(event.angleDelta().y()/120)))
        scale,shift=self.view(design)
        self.offset+=event.position()-(shift+(event.position()-origin)*(scale/old))
        self.update()
        event.accept()

    def paintEvent(self,event):
        with QPainter(self) as painter:
            gradient=QLinearGradient(0,0,self.width()*.25,self.height())
            gradient.setColorAt(0,QColor('#626b72'))
            gradient.setColorAt(.65,QColor('#c2c7ca'))
            gradient.setColorAt(1,QColor('white'))
            painter.fillRect(self.rect(),gradient)
            try:
                design=self.panel.design()
            except ValueError as error:
                painter.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,str(error))
                return
            scale,origin=self.view(design)
            painter.translate(origin)
            painter.scale(scale,scale)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            self.panel.paint_page(painter,design,self.panel.page.value()-1,True)
            if self.marquee:
                painter.setPen(QPen(QColor('#0078d4'),.35,Qt.PenStyle.DashLine))
                painter.setBrush(QColor(0,120,212,30))
                painter.drawRect(self.marquee)

    def scene(self,event):
        try:
            design=self.panel.design()
        except ValueError:
            return None
        scale,origin=self.view(design)
        return design,(event.position()-origin)/scale,scale

    def mouseDoubleClickEvent(self,event):
        scene=self.scene(event)
        if not scene or event.button()!=Qt.MouseButton.LeftButton:
            return
        design,point,_=scene
        s,width,height,_,_=design
        if not QRectF(0,0,width,height).contains(point):
            return
        margin=max(6,s['margin'])
        if point.y()<=margin:
            self.panel.insert('header')
        elif point.y()>=height-margin:
            self.panel.insert('footer')

    def mousePressEvent(self,event):
        scene=self.scene(event)
        if not scene:
            return
        if event.button()==Qt.MouseButton.RightButton:
            self.drag=('pan',event.position(),self.offset)
            return
        if event.button()!=Qt.MouseButton.LeftButton:
            return
        design,point,scale=scene
        page=self.panel.page.value()-1
        s,_,_,_,_=design
        for index in reversed(range(len(self.panel.objects))):
            item=self.panel.objects[index]
            box=QRectF(item['x'],item['y'],item['w'],item['h'])
            if page==item['page'] and box.contains(point):
                self.panel.select(set(),index)
                self.drag=('object',point,index,item['x'],item['y'])
                return
        elements=list(self.panel.page_elements(design,page))
        for key,_,cell,props,_,rect in reversed(elements):
            near=(point-rect.bottomRight()).manhattanLength()*scale<12
            if rect.contains(point) or cell.contains(point) or (near and key in self.panel.selected):
                if key not in self.panel.selected:
                    self.panel.select({key})
                values={k:p.copy() for k,_,_,p,_,_ in elements if k in self.panel.selected}
                mode='resize' if near else 'move'
                self.drag=(mode,point,values,cell.width())
                return
        self.panel.select(set())
        self.drag=('marquee',point)

    def mouseMoveEvent(self,event):
        if not self.drag:
            return
        mode=self.drag[0]
        if mode=='pan':
            self.offset=self.drag[2]+event.position()-self.drag[1]
            self.update()
            return
        scene=self.scene(event)
        if not scene:
            return
        design,point,_=scene
        delta=point-self.drag[1]
        page=self.panel.page.value()-1
        if mode=='marquee':
            self.marquee=QRectF(self.drag[1],point).normalized()
            return self.update()
        if mode=='object':
            _,_,index,x,y=self.drag
            self.panel.objects[index].update(x=x+delta.x(),y=y+delta.y())
        else:
            if delta.manhattanLength()<.05:
                return
            _,_,values,cell=self.drag
            for key,original in values.items():
                current=self.panel.formats.setdefault(key,{})
                if mode=='move':
                    current.update(dx=original.get('dx',0)+delta.x(),dy=original.get('dy',0)+delta.y())
                else:
                    default=self.panel.overrides.get(key,design[0]['scale'])
                    base=original.get('scale',default)
                    current['scale']=max(10,min(250,base+max(delta.x(),delta.y())*100/cell))
        self.update()

    def mouseReleaseEvent(self,event):
        if not self.drag:
            return
        mode=self.drag[0]
        if mode=='marquee' and self.marquee and self.marquee.width()>0 and self.marquee.height()>0:
            scene=self.scene(event)
            if scene:
                page=self.panel.page.value()-1
                keys={key for key,_,_,_,_,rect in self.panel.page_elements(scene[0],page)
                      if self.marquee.intersects(rect)}
                self.panel.select(keys)
        if mode=='resize':
            self.panel.build_properties()
        self.drag=None
        self.marquee=None
        self.update()
