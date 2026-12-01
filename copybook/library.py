from collections import defaultdict, deque
from time import perf_counter
from PyQt6.QtCore import Qt, QSize, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QLineEdit,
                             QCheckBox,QScrollArea,QToolButton,QDialog,QPushButton)
from .icons import icon


class LibraryBrowser(QWidget):
    example_selected=pyqtSignal(int)

    def __init__(self,app):
        super().__init__()
        self.app=app
        self.selected_chars=set()
        self.checks={}
        self.current_index=-1
        self.dirty=True
        self.pending=deque()
        self.thumbnail_timer=QTimer(self)
        self.thumbnail_timer.setInterval(10)
        self.thumbnail_timer.timeout.connect(self.load_thumbnails)
        outer=QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        tools=QHBoxLayout()
        outer.addLayout(tools)
        self.all=QCheckBox('全选')
        self.all.setTristate(True)
        self.all.clicked.connect(self.select_all)
        tools.addWidget(self.all)
        self.search=QLineEdit()
        self.search.setPlaceholderText('搜索原字、作品或拓片')
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        tools.addWidget(self.search,1)
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        outer.addWidget(self.scroll,1)

    def showEvent(self,event):
        super().showEvent(event)
        if self.dirty:
            self.rebuild()
        elif self.pending:
            self.thumbnail_timer.start()

    def hideEvent(self,event):
        self.thumbnail_timer.stop()
        super().hideEvent(event)

    def refresh(self):
        self.dirty=True
        if self.isVisible():
            self.rebuild()

    def reset(self):
        self.selected_chars.clear()
        self.search.clear()

    def select_all(self, checked):
        self.selected_chars={item['text'] for item in self.app.items} if checked else set()
        for char,box in self.checks.items():
            box.blockSignals(True)
            box.setChecked(char in self.selected_chars)
            box.blockSignals(False)
        self.update_all()

    def select_char(self,char,checked):
        if checked:
            self.selected_chars.add(char)
        else:
            self.selected_chars.discard(char)
        self.update_all()

    def update_all(self):
        chars={item['text'] for item in self.app.items}
        self.selected_chars.intersection_update(chars)
        self.all.setEnabled(bool(chars))
        self.all.setCheckState(Qt.CheckState.Unchecked if not self.selected_chars else
                               Qt.CheckState.Checked if self.selected_chars==chars else Qt.CheckState.PartiallyChecked)
        self.all.setToolTip(f'全库已选 {len(self.selected_chars)} / {len(chars)} 个字')

    def source_name(self,item):
        return self.app.image_names.get(item['image'],item['image'])

    def preview(self,item,size):
        graphic=self.app.preview_glyph(item['text'],self.app.example_key(item))
        if graphic:
            return graphic.scaled(size,size,Qt.AspectRatioMode.KeepAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation)
        return None

    def apply_thumbnail(self,button,item,size):
        graphic=self.preview(item,size)
        if graphic:
            button.setText('')
            button.setIcon(QIcon(graphic))
            button.setIconSize(QSize(size,size))

    def load_thumbnails(self):
        deadline=perf_counter()+.012
        while self.pending and perf_counter()<deadline:
            self.apply_thumbnail(*self.pending.popleft())
        if not self.pending:
            self.thumbnail_timer.stop()

    def thumbnail(self,index,item,size,callback,deferred=False):
        button=QToolButton()
        button.setFixedSize(size+8,size+8)
        button.setToolTip(self.source_name(item))
        button.setAccessibleName(f"{item['text']} · {self.source_name(item)}")
        button.setText(item['text'])
        if deferred:
            self.pending.append((button,item,size))
        else:
            self.apply_thumbnail(button,item,size)
        button.clicked.connect(lambda checked=False:callback(index))
        return button

    def choose(self,index):
        self.current_index=index
        self.example_selected.emit(index)

    def rebuild(self):
        self.dirty=False
        self.thumbnail_timer.stop()
        self.pending.clear()
        self.choose(-1)
        host=QWidget()
        rows=QVBoxLayout(host)
        rows.setContentsMargins(8,6,8,8)
        self.checks={}
        query=self.search.text().strip().casefold()
        matches=defaultdict(lambda:defaultdict(list))
        works_by_image={}
        for index,item in enumerate(self.app.items):
            char=item['text']
            key=item['image']
            if key not in works_by_image:
                works_by_image[key]=self.app.work_name(key)
            work=works_by_image[key]
            if not query or any(query in value.casefold() for value in (char,work,self.source_name(item))):
                matches[char][work].append((index,item))
        for char,works in matches.items():
            card=QWidget()
            card.setObjectName('libraryCard')
            card.setStyleSheet('QWidget#libraryCard {border:1px solid #dce3df;border-radius:7px;background:white;}')
            layout=QVBoxLayout(card)
            check=QCheckBox(f'{char} · {sum(map(len,works.values()))}')
            check.setChecked(char in self.selected_chars)
            check.toggled.connect(lambda value,char=char:self.select_char(char,value))
            self.checks[char]=check
            header=QHBoxLayout()
            header.addWidget(check)
            eye=QToolButton()
            eye.setIcon(icon('eye'))
            eye.setCheckable(True)
            eye.setToolTip('显示字例')
            eye.setAccessibleName(f'显示「{char}」字例')
            header.addWidget(eye)
            header.addStretch()
            layout.addLayout(header)
            previews=QWidget()
            previews.setLayout(QVBoxLayout())
            previews.layout().setContentsMargins(0,0,0,0)
            previews.hide()
            layout.addWidget(previews)
            eye.toggled.connect(lambda checked, char=char, works=works, previews=previews, eye=eye:
                                self.toggle_previews(checked,char,works,previews,eye))
            rows.addWidget(card)
        if not matches:
            rows.addWidget(QLabel('没有匹配的字例' if query else '字库暂无字例'))
        rows.addStretch()
        self.scroll.setWidget(host)
        self.update_all()
        if self.pending and self.isVisible():
            self.thumbnail_timer.start()

    def toggle_previews(self, checked, char, works, previews, eye):
        layout=previews.layout()
        if checked and layout.count()==0:
            for work,examples in works.items():
                row=QHBoxLayout()
                name=QLabel(work)
                name.setWordWrap(True)
                name.setToolTip(work)
                name.setFixedWidth(84)
                row.addWidget(name)
                for index,item in examples[:5]:
                    row.addWidget(self.thumbnail(index,item,44,self.choose,deferred=True))
                row.addStretch(1)
                details=QToolButton()
                details.setIcon(icon('dots'))
                details.setToolTip(f'查看 {work} 的全部字例')
                details.setAccessibleName(details.toolTip())
                details.clicked.connect(lambda checked=False,char=char,work=work:self.show_examples(char,work))
                row.addWidget(details)
                layout.addLayout(row)
        previews.setVisible(checked)
        eye.setToolTip('收起字例' if checked else '显示字例')
        if checked and self.pending and self.isVisible():
            self.thumbnail_timer.start()

    def show_examples(self,char,work):
        examples=[(i,item) for i,item in enumerate(self.app.items)
                  if item['text']==char and self.app.work_name(item['image'])==work]
        if not examples:
            return
        dialog=QDialog(self)
        dialog.setWindowTitle(f'{char} · {work} · {len(examples)} 个字例')
        dialog.resize(650,540)
        layout=QVBoxLayout(dialog)
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll,2)
        host=QWidget()
        grid=QGridLayout(host)
        scroll.setWidget(host)
        image=QLabel()
        image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(image,3)
        metadata=QLabel()
        metadata.setWordWrap(True)
        layout.addWidget(metadata)
        selected=examples[0][0]
        def display(index):
            nonlocal selected
            selected=index
            item=self.app.items[index]
            graphic=self.preview(item,250)
            if graphic:
                image.setPixmap(graphic)
            else:
                image.setText(item['text'])
            metadata.setText(f"{self.source_name(item)} · 原图范围：{', '.join(map(str,item['box']))}")
        for i,(index,item) in enumerate(examples):
            grid.addWidget(self.thumbnail(index,item,58,display),i//6,i%6)
        display(selected)
        button=QPushButton('查看所选字例资料')
        button.clicked.connect(dialog.accept)
        layout.addWidget(button)
        if dialog.exec():
            self.choose(selected)
