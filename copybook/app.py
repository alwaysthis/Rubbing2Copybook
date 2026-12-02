from unicodedata import category
from PyQt6.QtGui import QCursor, QColor, QPainter, QPainterPath, QPen, QShortcut, QKeySequence, QPdfWriter, QPageSize, QPageLayout
import sys
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QLabel, QVBoxLayout,
    QHBoxLayout, QComboBox, QGroupBox, QPushButton, QTabWidget,
    QFormLayout, QLineEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox,
    QFileDialog, QDialog, QSplitter, QStackedWidget, QStatusBar, QDialogButtonBox, QSizePolicy, QToolButton, QMenu, QCheckBox)
from PyQt6.QtCore import Qt, QSettings, QRectF, QPointF, QSize, QSizeF, QMarginsF, QSaveFile, QIODevice
from .qt_canvas import RubbingCanvas, Messages, pixmap
from .ui_reference.widgets.theme import (
    BASE_STYLE, CONTROLS, ICON_BUTTONS, WORKSPACE_TABS, PANELS, PANE_FRAMES,
    SLIDERS, WheelGuard, stepper_css, apply_menu_theme,
)
from .icons import icon
from .app_menu import install_menu
from .project_tree import ProjectTree, ProjectSplit, walk
from .window_chrome import TitleBar, WindowSurface, LightDialogTitles, copybook_mark, brush_icon
from .ocr import is_han
from .layout_panel import LayoutPage
from .library import LibraryBrowser
from .ui_reference.widgets.workspace_tabs import StructureTabs, WorkspaceTabBar
from .ui_reference.widgets.panels import framed_panel

STYLE = (BASE_STYLE + CONTROLS + ICON_BUTTONS + WORKSPACE_TABS + stepper_css()
         + SLIDERS + PANELS + PANE_FRAMES + """
QPlainTextEdit {
    background:#fff; border:1px solid #cbd2cf; border-radius:4px; padding:8px;
}
QPlainTextEdit:focus {border-color:#0078d4;}
QMainWindow {background:transparent;}
QPushButton#cutAction, QPushButton#cutOptions {border-radius:0;}
QPushButton#cutAction {border-top-left-radius:4px; border-bottom-left-radius:4px;}
QPushButton#cutOptions {
    border-left:0; border-top-right-radius:4px; border-bottom-right-radius:4px;
    padding-left:8px; padding-right:8px; font-weight:700; font-size:15px;
}
QWidget#copybookTitleBar {background:transparent;}
QTreeWidget#projectTree {background:white; padding:2px; border:0;}
QTreeWidget#projectTree::item {padding:4px 2px; background:transparent;}
QTreeWidget#projectTree::item:selected, QTreeWidget#projectTree::item:hover,
QTreeWidget#projectTree::item:hover:enabled:!selected, QTreeWidget#projectTree::branch:selected,
QTreeWidget#projectTree::branch:hover {background:transparent;}
QLabel#emptyWorkspace {background:transparent;}
QLineEdit#rubbingName, QLineEdit#rubbingName:focus {
    border:0; background:transparent; padding:2px; font-weight:600;
}
QWidget#copybookTitleBar QToolButton {color:#42564b;}
QGroupBox {margin-top:13px; padding-top:9px;}
QGroupBox::title {top:0px;}
""")

import json
import os
from base64 import b64decode, b64encode
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageOps
from .segmentation import suggest_regions
from .region_editor import RegionEditor


class PageArrow(QPushButton):
    def __init__(self, direction, label):
        super().__init__()
        self.direction = direction
        self.setFixedSize(28, 38)
        self.setAccessibleName(label)
        self.setToolTip(label)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor('#bdc9c0' if not self.isEnabled() else
                       '#263f32' if self.underMouse() or self.hasFocus() else '#597464')
        painter.setBrush(color)
        painter.setPen(QPen(color, 1.8, join=Qt.PenJoinStyle.RoundJoin))
        center = QRectF(self.rect()).center()
        direction = self.direction
        shape = QPainterPath()
        shape.moveTo(center+QPointF(direction*4,0))
        shape.lineTo(center+QPointF(-direction*3,-5))
        shape.lineTo(center+QPointF(-direction*3,5))
        shape.closeSubpath()
        painter.drawPath(shape)


class RubbingName(QLineEdit):
    def __init__(self):
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setReadOnly(True)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if not self.hasFocus():
                self.setFocus(Qt.FocusReason.MouseFocusReason)
                event.accept()
                return
            if self.isReadOnly():
                self.setReadOnly(False)
                self.selectAll()
                event.accept()
                return
        super().mousePressEvent(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.setReadOnly(True)


class App:
    def __init__(self, root):
        self.root = root
        self.messages = Messages(root)
        root.setWindowTitle('拓字成帖')
        self.project = None
        self.directory_settings = QSettings("Rubbing2Copybook", "Rubbing2Copybook")
        self.glyph_cache = {}
        self.library_source = None
        self.image = None
        self.images = {}
        self.image_names = {}
        self.image_key = ""
        self.items = []
        self.region_clipboard = None
        self.transcription_drafts = {}
        self.selection_locked = False
        self.saved_splits = {}
        self.show_regions = True
        self.show_transcriptions = False
        self.reading_order = 0
        self.suggestions = []
        self.build_workspace()

    def build_workspace(self):
        root = self.root
        root.resize(1180, 800)
        central = WindowSurface()
        root.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        title_bar = TitleBar(root)
        title_bar.finish(install_menu(title_bar, self))
        outer.addWidget(title_bar)
        self.tabs = StructureTabs()
        self.tabs.setObjectName('structureTabs')
        self.tabs.setTabBar(WorkspaceTabBar())
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.tabs.removeTab)
        self.workspace_stack = QStackedWidget()
        self.workspace_stack.setStyleSheet('QStackedWidget {background:#FAFAFD;}')
        welcome = QLabel()
        welcome.setObjectName('emptyWorkspace')
        welcome.setAlignment(Qt.AlignmentFlag.AlignCenter)
        welcome.setPixmap(copybook_mark(208, device_scale=welcome.devicePixelRatioF()))
        self.workspace_stack.addWidget(welcome)
        work_panel = framed_panel(self.tabs, 'workPanel')
        surround = QWidget()
        surround.setStyleSheet('QWidget#workspaceSurround {background:#fafafd;}')
        surround.setObjectName('workspaceSurround')
        frame = QVBoxLayout(surround)
        frame.setContentsMargins(0, 0, 0, 0)
        frame.addWidget(work_panel)
        self.workspace_stack.addWidget(surround)
        self.tabs.currentChanged.connect(
            lambda _: self.workspace_stack.setCurrentIndex(int(self.tabs.count() > 0)))
        self.project_split = ProjectSplit(Qt.Orientation.Horizontal)
        self.project_split.setHandleWidth(5)
        self.project_split.setChildrenCollapsible(False)
        self.project_tree = ProjectTree(self)
        navigation = QWidget()
        navigation_layout = QVBoxLayout(navigation)
        navigation_layout.setContentsMargins(2, 2, 2, 0)
        navigation_layout.setSpacing(4)
        creation = QHBoxLayout()
        creation.setSpacing(4)
        for label, kind in (('新建作品集', 'collection'), ('新建作品', 'work')):
            button = QToolButton()
            button.setIcon(icon('new_'+kind))
            button.setIconSize(QSize(18, 18))
            button.setFixedSize(29, 28)
            button.setStyleSheet('QToolButton {border:0;}')
            button.setToolTip(label)
            button.setAccessibleName(label)
            button.clicked.connect(lambda checked=False, kind=kind:
                                   self.project_tree.new_entry(kind, self.project_tree.currentItem()))
            creation.addWidget(button)
        creation.addStretch()
        navigation_layout.addLayout(creation)
        navigation_layout.addWidget(self.project_tree, 1)
        self.project_panel = framed_panel(navigation, 'projectPanel')
        self.project_split.addWidget(self.project_panel)
        self.project_split.addWidget(self.workspace_stack)
        self.project_split.setStretchFactor(0, 0)
        self.project_split.setStretchFactor(1, 1)
        self.project_split.setSizes([220, 960])
        self.project_panel.hide()
        body = QVBoxLayout()
        body.setContentsMargins(4, 3, 4, 2)
        body.addWidget(self.project_split)
        outer.addLayout(body, 1)
        cut = QSplitter(Qt.Orientation.Horizontal)
        self.rubbing_tab = cut
        cut.setParent(self.tabs)
        cut.hide()
        cut.setContentsMargins(10, 14, 10, 8)
        workspace = QWidget()
        work = QVBoxLayout(workspace)
        work.setContentsMargins(8, 0, 8, 0)
        work.setSpacing(5)
        toolbar_host = QWidget()
        toolbar_host.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        toolbar = QHBoxLayout(toolbar_host)
        toolbar.setContentsMargins(0, 0, 0, 0)
        work.addWidget(toolbar_host)
        toolbar.addStretch()
        self.button(toolbar, '导入拓片', self.import_image)
        split_action = QHBoxLayout()
        split_action.setSpacing(0)
        toolbar.addLayout(split_action)
        action = self.button(split_action, '切分区域', self.detect_regions)
        action.setObjectName('cutAction')
        options = self.button(split_action, '', self.show_cut_settings)
        action.setFixedHeight(28)
        options.setFixedSize(30, 28)
        options.setIcon(icon('dots'))
        options.setIconSize(QSize(17, 17))
        options.setObjectName('cutOptions')
        options.setAccessibleName('切分设置')
        options.setToolTip('切分设置')
        self.button(toolbar, '保存切分', self.save_splits)
        self.button(toolbar, '清除切分', self.clear_splits)
        self.button(toolbar, '匹配释文', self.match_transcription)
        visibility = QToolButton()
        visibility.setIcon(icon('eye'))
        visibility.setToolTip('显示选项')
        visibility.setAccessibleName('显示选项')
        visibility.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(visibility)
        apply_menu_theme(menu)
        for title, attribute in (('切分区域','show_regions'), ('释文','show_transcriptions')):
            action = menu.addAction(title)
            action.setCheckable(True)
            action.setChecked(getattr(self,attribute))
            action.toggled.connect(lambda value,attribute=attribute:self.set_visibility(attribute,value))
        visibility.setMenu(menu)
        toolbar.addWidget(visibility)
        toolbar.addStretch()
        self.rubbing_name = RubbingName()
        self.rubbing_name.setObjectName('rubbingName')
        self.rubbing_name.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.rubbing_name.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.rubbing_name.setFixedHeight(24)
        self.rubbing_name.setPlaceholderText('尚未导入拓片')
        self.rubbing_name.setToolTip('选中后单击重命名，按 Enter 保存')
        self.rubbing_name.setEnabled(False)
        self.rubbing_name.editingFinished.connect(self.rename_rubbing)
        work.addWidget(self.rubbing_name)
        spread_host = QWidget()
        spread_host.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        spread = QHBoxLayout(spread_host)
        spread.setContentsMargins(0, 0, 0, 0)
        work.addWidget(spread_host, 1)
        self.previous_page = PageArrow(-1, '上一张拓片')
        self.previous_page.clicked.connect(lambda: self.turn_page(-1))
        spread.addWidget(self.previous_page)
        self.cv = RubbingCanvas()
        self.cv.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.region_shortcuts = []
        for key, callback in ((QKeySequence.StandardKey.Delete, self.delete_region),
                              (QKeySequence.StandardKey.Copy, self.copy_region),
                              (QKeySequence.StandardKey.Paste, self.paste_region)):
            shortcut = QShortcut(QKeySequence(key), self.cv)
            shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
            shortcut.activated.connect(callback)
            self.region_shortcuts.append(shortcut)
        self.cv.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        spread.addWidget(self.cv, 1)
        self.next_page = PageArrow(1, '下一张拓片')
        self.next_page.clicked.connect(lambda: self.turn_page(1))
        spread.addWidget(self.next_page)
        self.previous_page.setEnabled(False)
        self.next_page.setEnabled(False)
        for event, handler in [('<ButtonPress-1>', self.start_selection),
                               ('<B1-Motion>', self.move_selection),
                               ('<ButtonRelease-1>', self.end_selection),
                               ('<Motion>', self.update_cursor)]:
            self.cv.bind(event,handler)
        cut.addWidget(workspace)
        self.cut_settings = QDialog(root)
        self.cut_settings.setWindowTitle('切分设置')
        fields = QFormLayout(self.cut_settings)
        fields.addRow(QLabel('大致行列数仅用于自动切分。'))
        self.columns = QSpinBox()
        self.columns.setRange(1,50)
        self.columns.setValue(7)
        self.rows = QSpinBox()
        self.rows.setRange(1,100)
        self.rows.setValue(9)
        fields.addRow('约几列',self.columns)
        fields.addRow('每列约几字',self.rows)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.cut_settings.accept)
        buttons.rejected.connect(self.cut_settings.reject)
        fields.addRow(buttons)
        self.cv.bind('<RightClick>', self.region_menu)

        self.library_tab = QWidget(self.tabs)
        self.library_tab.hide()
        library = QHBoxLayout(self.library_tab)
        library.setContentsMargins(12, 16, 12, 12)
        self.library_browser = LibraryBrowser(self)
        self.library_browser.example_selected.connect(self.show_library_record)
        library.addWidget(self.library_browser, 1)
        details = self.group(library, '字例资料')
        self.record = QLabel()
        self.record.setWordWrap(True)
        self.record.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        details.addWidget(self.record)
        self.record_preview = QLabel()
        self.record_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        details.addWidget(self.record_preview, 1)
        self.button(details, '查看原拓片', self.locate_example)
        self.button(details, '后处理字例', self.process_char)
        delete_button = self.button(details, '删除字例', self.delete_char)
        delete_button.setToolTip('有勾选时删除这些字的全部字例，否则删除当前查看的字例')
        self.show_library_record(-1)

        self.layout_tab = LayoutPage(self.export, self.preview_glyph, self.layout_examples, self.layout_works)
        self.layout_tab.setParent(self.tabs)
        self.layout_tab.hide()
        self.status = QStatusBar(central)
        self.status.setFixedHeight(central.status_height)
        self.status.setStyleSheet(
            'QStatusBar, QStatusBar QLabel, QStatusBar QSizeGrip {background:transparent;border:0;}')
        outer.addWidget(self.status)
        self.status.showMessage('新建或打开项目以开始')

        def update_shell(edge_to_edge):
            central.set_edge_to_edge(edge_to_edge)
            outer.setContentsMargins(0, 0 if edge_to_edge else 1, 0, 0)
            self.status.setSizeGripEnabled(not edge_to_edge)

        title_bar.edge_to_edge_changed.connect(update_shell)
        update_shell(root.isMaximized() or root.isFullScreen())

    def show_library_record(self, index):
        self.record_preview.clear()
        index = self.library_index()
        if not 0 <= index < len(self.items):
            self.record.setText('请选择字例')
            return
        item = self.items[index]
        box = item['box']
        processed = '已后处理' if 'processed_png' in item else '原拓片'
        self.record.setText(f"{item['text']}   ·   {processed}\n{item['image']}\n归属：{self.work_name(item['image'])}\n原图范围：{', '.join(map(str, box))}")
        try:
            image = self.glyph_image(item) if 'processed_png' in item else self.read_library_source(item['image']).crop(box)
            image.thumbnail((300,300))
            self.record_preview.setPixmap(pixmap(image))
        except (OSError, ValueError) as error:
            self.record.setText(self.record.text() + f'\n{error}')

    def work_name(self, image_key):
        def search(nodes, path):
            for entry in nodes:
                if entry['kind']=='image' and entry['key']==image_key:
                    return ' / '.join(path)
                result = search(entry['children'], path+[entry['name']])
                if result:
                    return result
            return None
        return search(self.project_tree.nodes, []) or '未归属作品'

    def display_box(self, item):
        width,height = self.image.size
        x1,y1,x2,y2 = item['box']
        return (x1*self.w/width,y1*self.h/height,x2*self.w/width,y2*self.h/height)

    @staticmethod
    def overlaps(box, other):
        l,t,r,b = box
        x,y,w,h = other
        area = max(0,min(r,w)-max(l,x))*max(0,min(b,h)-max(t,y))
        return area >= .45*min((r-l)*(b-t),(w-x)*(h-y)) and area > 0

    def saved_on_page(self):
        return [item for item in self.items if item['image']==self.image_key]

    def set_visibility(self, attribute, value):
        setattr(self, attribute, value)
        self.draw_suggestions()
        self.draw_saved()
        self.cv.delete('selected')
        if self.show_regions and self.selection:
            self.draw_selection()

    def stored_boxes(self):
        return [self.display_box({'box': box}) for box in self.saved_splits.get(self.image_key, [])]

    def save_splits(self):
        if self.image is None:
            return
        boxes = self.original_boxes()
        self.saved_splits[self.image_key] = list({tuple(box):box for box in boxes}.values())
        self.save()
        self.draw_suggestions()

    def clear_splits(self):
        if self.image is None:
            return
        self.clear_selection()
        self.suggestions.clear()
        saved = self.saved_splits.pop(self.image_key, None)
        self.transcription_drafts = {key:text for key,text in self.transcription_drafts.items()
                                     if key[0] != self.image_key}
        self.draw_suggestions()
        self.draw_saved()
        if saved is not None:
            self.save()

    def draw_saved(self):
        self.cv.delete('saved')
        self.cv.labels = []
        self.cv.saved_marks = []
        if self.image is not None:
            for item in self.saved_on_page():
                box = self.display_box(item)
                if self.show_regions:
                    self.cv.create_rectangle(*box,outline='#80d1a3',width=2,tags='saved')
                    self.cv.saved_marks.append((box[2],box[1]))
                if self.show_transcriptions and item.get('text'):
                    self.cv.labels.append((box[0],box[1],item['text']))
        if self.image is not None and self.show_transcriptions:
            for box in self.suggestions:
                text = self.candidate_item(box)['text']
                if text:
                    self.cv.labels.append((box[0],box[1],text))
        self.cv.tag_raise('selected')
        self.cv.update()

    def candidate_item(self, box):
        width,height = self.image.size
        l,t,r,b = box
        original = [round(l*width/self.w),round(t*height/self.h),
                    round(r*width/self.w),round(b*height/self.h)]
        return {'text':self.transcription_drafts.get((self.image_key,tuple(original)), ''),
                'image':self.image_key,'box':original}

    def reading_entries(self, entries):
        if not entries:
            return []
        entries_by_box = {id(item['box']):item for item in entries}
        return [entries_by_box[id(box)] for box in
                self.ordered_boxes([item['box'] for item in entries],self.reading_order)]

    def region_menu(self, position):
        if self.image is None:
            return
        point = self.cv.image_point(QPointF(position))
        def inside(box):
            return box[0]<=point.x()<=box[2] and box[1]<=point.y()<=box[3]
        saved = next((item for item in self.saved_on_page() if inside(self.display_box(item))),None)
        box,_,candidate = self.hit_box(point.x(),point.y())
        if saved is None and box is None:
            return
        drafts = [self.candidate_item(region) for region in self.suggestions]
        current = saved or (drafts[candidate] if candidate is not None else self.candidate_item(box))
        entries = self.reading_entries(self.saved_on_page()+drafts)
        if all(entry is not current for entry in entries):
            entries.append(current)
        menu = QMenu(self.root)
        apply_menu_theme(menu)
        menu.addAction(icon('rename'),'后处理',lambda:self.process_entries(entries,current))
        def delete():
            if saved is not None:
                self.remove_example(saved)
            else:
                self.selection,self.selection_candidate = box,candidate
                self.delete_region()
        menu.addAction(icon('delete'),'删除',delete)
        menu.exec(self.cv.mapToGlobal(position))

    def directory(self, key):
        path = self.directory_settings.value(key, '', type=str)
        return path if path and Path(path).is_dir() else ''

    def remember_directory(self, key, path):
        if path:
            self.directory_settings.setValue(key, str(Path(path).parent))

    def activate_tab(self, page, title):
        if self.tabs.indexOf(page) < 0:
            self.tabs.addTab(page, title)
        self.tabs.setCurrentWidget(page)

    def show_rubbing(self):
        self.activate_tab(self.rubbing_tab, '拓片')

    def show_library(self):
        self.activate_tab(self.library_tab, '字库')
        self.library_browser.search.setFocus()

    def show_layout(self):
        self.activate_tab(self.layout_tab, '排版')
        self.layout_tab.content.setFocus()

    @staticmethod
    def button(layout, title, command):
        button = QPushButton(title)
        button.clicked.connect(command)
        layout.addWidget(button)
        return button

    @staticmethod
    def group(layout, title):
        group = QGroupBox(title)
        layout.addWidget(group)
        return QVBoxLayout(group)

    def new(self):
        path, _ = QFileDialog.getSaveFileName(self.root, '新建字帖项目', self.directory('projectDir'), '拓字成帖项目 (*.r2c)')
        if path and not Path(path).suffix:
            path += '.r2c'
        if not path:
            return
        self.remember_directory('projectDir', path)
        self.project_file = Path(path)
        self.project = self.project_file.parent
        self.items = []
        self.images = {}
        self.image_names = {}
        self.saved_splits = {}
        self.transcription_drafts.clear()
        self.library_source = None
        self.library_browser.reset()
        self.project_tree.load([])
        self.project_panel.show()
        self.refresh_pages()
        self.refresh()
        self.layout_tab.load({})
        self.save()

    def open(self):
        p, _ = QFileDialog.getOpenFileName(self.root, '打开项目', self.directory('projectDir'), '拓字成帖项目 (*.r2c *.json)')
        if not p:
            return
        project = Path(p).parent
        try:
            data = json.loads(Path(p).read_text(encoding='utf-8'))
            items = data['items']
            images = data.get('images', {})
            if 'images' not in data:
                for source in sorted((project / 'images').glob('*')):
                    if source.is_file():
                        key = str(source.relative_to(project))
                        images[key] = b64encode(source.read_bytes()).decode('ascii')
                for item in items:
                    source = project / item['image']
                    if item['image'] not in images and source.is_file():
                        images[item['image']] = b64encode(source.read_bytes()).decode('ascii')
        except (OSError, ValueError, KeyError) as error:
            self.messages.showerror('打开失败', str(error))
            return
        self.remember_directory('projectDir', p)
        self.project_file = Path(p)
        self.project = project
        self.items = items
        self.images = images
        self.image_names = data.get("image_names", {})
        self.saved_splits = data.get('saved_splits', {})
        self.transcription_drafts.clear()
        self.library_source = None
        self.library_browser.reset()
        self.project_tree.load(data.get('project_tree', []))
        if 'project_tree' not in data and images:
            self.project_tree.add_images(images)
            for entry in walk(self.project_tree.nodes):
                entry['name'] = self.image_names.get(entry['key'], entry['name'])
            self.project_tree.rebuild()
        self.project_panel.show()
        self.refresh()
        self.refresh_pages(data.get('active_image'))
        self.layout_tab.load(data.get('layout', {}))

    def save(self):
        if not self.project:
            return
        target = self.project_file
        temporary = target.with_name(target.name + '.tmp')
        data = {'version': 2, 'items': self.items, 'images': self.images,
                'active_image': self.image_key, 'image_names': self.image_names,
                'layout': self.layout_tab.settings(), 'project_tree': self.project_tree.nodes,
                'saved_splits': self.saved_splits}
        try:
            temporary.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            temporary.replace(target)
        except OSError as error:
            self.messages.showerror('保存失败', str(error))

    def import_image(self):
        if not self.project:
            self.messages.showinfo('提示', '请先新建或打开项目。')
            return
        paths, _ = QFileDialog.getOpenFileNames(self.root, '导入拓片', self.directory('importDir'), '图片 (*.jpg *.jpeg *.png *.tif *.tiff)')
        added = []
        errors = []
        for path in paths:
            source = Path(path)
            try:
                raw = source.read_bytes()
                with Image.open(BytesIO(raw)) as image:
                    image.load()
            except (OSError, ValueError) as error:
                errors.append(f'{source.name}: {error}')
                continue
            key = source.name
            index = 2
            while key in self.images:
                key = f'{source.stem} ({index}){source.suffix}'
                index += 1
            self.images[key] = b64encode(raw).decode('ascii')
            added.append(key)
        if added:
            self.remember_directory('importDir', paths[0])
            self.project_tree.add_images(added)
            self.activate_tab(self.rubbing_tab, '拓片')
            self.refresh_pages(added[0])
            self.save()
        if errors:
            self.messages.showwarning('部分图片无法导入', '\n'.join(errors))

    def show_cut_settings(self):
        old_columns, old_rows = self.columns.value(), self.rows.value()
        if not self.cut_settings.exec():
            self.columns.setValue(old_columns)
            self.rows.setValue(old_rows)

    def visible_images(self):
        return [entry['key'] for entry in walk(self.project_tree.nodes)
                if entry['kind'] == 'image' and entry['key'] in self.images]

    def refresh_pages(self, selected=None):
        keys = self.visible_images()
        self.select_page(selected if selected in keys else next(iter(keys), ''))

    def update_page_buttons(self, select_current=True):
        keys = self.visible_images()
        index = keys.index(self.image_key) if self.image_key in keys else -1
        self.previous_page.setEnabled(index > 0)
        self.next_page.setEnabled(bool(keys) and index < len(keys)-1)
        if not select_current:
            return
        for entry in walk(self.project_tree.nodes):
            if entry['key'] == self.image_key and entry['kind'] == 'image':
                item = self.project_tree.widgets.get(entry['id'])
                if item is not None:
                    self.project_tree.setCurrentItem(item)
                break

    def turn_page(self, step):
        keys = self.visible_images()
        index = keys.index(self.image_key) if self.image_key in keys else -1
        if 0 <= index+step < len(keys):
            self.select_page(keys[index+step])

    def copy_rubbing(self, key):
        path = Path(key)
        number = 2
        candidate = f'{path.stem} ({number}){path.suffix}'
        while candidate in self.images:
            number += 1
            candidate = f'{path.stem} ({number}){path.suffix}'
        self.images[candidate] = self.images[key]
        return candidate

    def update_rubbing_name(self, key, name, source=None):
        self.image_names[key] = name
        if key == self.image_key:
            self.rubbing_name.setText(name)
            self.status.showMessage(name)
        if source is None:
            for entry in walk(self.project_tree.nodes):
                if entry['kind'] == 'image' and entry['key'] == key:
                    entry['name'] = name
                    self.project_tree.rebuild(entry['id'])
                    break

    def rename_rubbing(self):
        self.rubbing_name.setReadOnly(True)
        if self.image_key not in self.images:
            return
        original = self.image_names.get(self.image_key, Path(self.image_key).name)
        name = self.rubbing_name.text().strip()
        self.rubbing_name.setText(name or original)
        if name and name != original:
            self.update_rubbing_name(self.image_key, name)
            self.save()
            self.refresh()

    def read_image(self, key):
        if key not in self.images:
            raise ValueError(f'项目缺少原片：{key}')
        with Image.open(BytesIO(b64decode(self.images[key]))) as image:
            return image.convert('RGB')

    def read_library_source(self,key):
        if key == self.image_key and self.image is not None:
            return self.image
        data = self.images.get(key)
        cached = self.library_source
        if cached is not None and cached[0] == key and cached[1] is data:
            return cached[2]
        image = self.read_image(key)
        self.library_source = (key,data,image)
        return image

    def select_page(self, key):
        if hasattr(self, 'drag_start'):
            del self.drag_start
        self.image_key = key
        name = self.image_names.get(key, Path(key).name) if key else ''
        self.rubbing_name.setReadOnly(True)
        self.rubbing_name.setText(name)
        self.rubbing_name.setEnabled(bool(key))
        self.update_page_buttons()
        self.status.showMessage(name or '请导入拓片')
        self.image = None
        self.selection = None
        self.suggestions = []
        self.cv.delete('all')
        self.cv.labels = []
        self.cv.saved_marks = []
        self.cv.reset_view(0, 0)
        if self.image_key:
            try:
                self.image = self.read_image(self.image_key)
                self.show_image()
            except (OSError, ValueError) as error:
                self.messages.showerror('无法显示原片', str(error))

    def show_image(self):
        if self.image is None: return
        im = self.image.copy()
        im.thumbnail((520, 535))
        display = self.image.copy()
        display.thumbnail((3000, 3000))
        self.cv.delete('all')
        self.cv.append('', 'scaled_image', (QRectF(0, 0, im.width, im.height), pixmap(display)))
        self.w, self.h = im.size; self.selection = None
        self.cv.reset_view(self.w, self.h)
        self.display_image = im
        self.draw_saved()
        self.suggestions = self.stored_boxes()
        self.draw_suggestions()
        self.selection_candidate = None

    def detect_regions(self):
        if self.image is None:
            self.messages.showinfo('提示', '请先导入拓片。')
            return
        try:
            columns, rows = int(self.columns.value()), int(self.rows.value())
            if not (1 <= columns <= min(50, self.w // 8)
                    and 1 <= rows <= min(100, self.h // 8)):
                raise ValueError
        except ValueError:
            self.messages.showerror('参数错误', '请输入有效的列数及每列字数。')
            return
        self.selection_candidate = None
        saved = self.stored_boxes()
        protected = saved + [self.display_box(item) for item in self.saved_on_page()]
        self.suggestions = saved + [box for box in suggest_regions(self.display_image, columns, rows)
                                    if not any(self.overlaps(box, other) for other in protected)]
        self.selection = None
        self.cv.delete('selected')
        self.draw_suggestions()

    def draw_suggestions(self):
        self.cv.delete('suggestions')
        if self.show_regions and self.image is not None:
            stored = {tuple(box) for box in self.saved_splits.get(self.image_key, [])}
            for box in self.suggestions:
                color = '#c7aa63' if tuple(self.candidate_item(box)['box']) in stored else '#ffab40'
                self.cv.create_rectangle(*box, outline=color, tags='suggestions')
        self.cv.tag_raise('selected')

    def over_image(self, x, y):
        return self.image is not None and 0 <= x <= self.w and 0 <= y <= self.h

    def clear_selection(self):
        self.selection = None
        self.selection_candidate = None
        self.selection_locked = False
        self.cv.delete('selected')

    def start_selection(self, event):
        if not self.show_regions or not self.over_image(event.x, event.y):
            self.clear_selection()
            return
        self.cv.setFocus(Qt.FocusReason.MouseFocusReason)
        x, y = event.x, event.y
        box, mode, candidate = self.hit_box(x, y)
        self.drag_start = (x, y)
        self.drag_original = box
        self.drag_mode = mode
        self.drag_candidate = candidate

    def hit_box(self, x, y):
        if not self.over_image(x, y):
            return None, 'outside', None
        if not self.show_regions:
            return None, 'outside', None
        tolerance = 5 / self.cv.scale()
        for item in self.saved_on_page():
            box = self.display_box(item)
            l,t,r,b = box
            if l <= x <= r and t <= y <= b:
                return box, 'locked', None
        boxes = [(self.selection, getattr(self, 'selection_candidate', None))]
        boxes.extend((box, index) for index, box in enumerate(self.suggestions))
        for box, candidate in boxes:
            if box is None:
                continue
            x1,y1,x2,y2 = box
            if not (x1-tolerance <= x <= x2+tolerance and y1-tolerance <= y <= y2+tolerance):
                continue
            horizontal = ('w' if x-x1 <= x2-x else 'e') if min(abs(x-x1),abs(x-x2)) <= tolerance else ''
            vertical = ('n' if y-y1 <= y2-y else 's') if min(abs(y-y1),abs(y-y2)) <= tolerance else ''
            return box, vertical+horizontal or 'move', candidate
        return None, 'new', None

    def update_cursor(self, event):
        cursors = {'nw':'size_nw_se','se':'size_nw_se','ne':'size_ne_sw','sw':'size_ne_sw',
                   'w':'horizontal','e':'horizontal','n':'vertical','s':'vertical',
                   'move':'size_all','new':'crosshair','outside':'arrow','locked':'arrow'}
        _, action, _ = self.hit_box(event.x, event.y)
        self.cv.configure(cursor=cursors[action])

    def move_selection(self, event):
        if not hasattr(self,'drag_start') or self.image is None or self.drag_mode == 'locked': return
        x=max(0,min(self.w,event.x)); y=max(0,min(self.h,event.y))
        sx,sy=self.drag_start
        if self.drag_mode == 'new': box=(sx,sy,x,y)
        elif self.drag_mode == 'move':
            x1,y1,x2,y2=self.drag_original
            dx=max(-x1,min(self.w-x2,x-sx)); dy=max(-y1,min(self.h-y2,y-sy))
            box=(x1+dx,y1+dy,x2+dx,y2+dy)
        else:
            x1,y1,x2,y2=self.drag_original
            box=(x if 'w' in self.drag_mode else x1, y if 'n' in self.drag_mode else y1,
                 x if 'e' in self.drag_mode else x2, y if 's' in self.drag_mode else y2)
        self.selection=(min(box[0],box[2]),min(box[1],box[3]),max(box[0],box[2]),max(box[1],box[3]))
        self.draw_selection()

    def end_selection(self, event):
        if not hasattr(self, 'drag_start'):
            return
        sx, sy = self.drag_start
        moved = max(abs(event.x-sx), abs(event.y-sy))*self.cv.scale() >= 3
        self.selection_locked = self.drag_mode == 'locked'
        candidate = self.drag_candidate
        if moved and not self.selection_locked:
            self.move_selection(event)
            x1,y1,x2,y2 = self.selection
            if x2-x1 >= 1 and y2-y1 >= 1:
                if candidate is None:
                    candidate = len(self.suggestions)
                    self.suggestions.append(self.selection)
                else:
                    previous = self.candidate_item(self.suggestions[candidate])
                    text = self.transcription_drafts.pop((self.image_key,tuple(previous['box'])), None)
                    if text is not None:
                        updated = self.candidate_item(self.selection)
                        self.transcription_drafts[(self.image_key,tuple(updated['box']))] = text
                    self.suggestions[candidate] = self.selection
                self.draw_suggestions()
            else:
                self.selection = self.drag_original
        else:
            self.selection = self.drag_original
        if self.selection is None:
            self.clear_selection()
        self.selection_candidate = candidate
        self.cv.delete('selected')
        if self.selection:
            self.draw_selection()
        del self.drag_start
        self.update_cursor(event)

    def delete_region(self):
        if not self.selection:
            return
        index = self.selection_candidate
        if index is not None:
            box = self.candidate_item(self.suggestions.pop(index))['box']
            stored = self.saved_splits.get(self.image_key, [])
            if box in stored:
                stored.remove(box)
                self.save()
        self.selection = None
        self.selection_candidate = None
        self.selection_locked = False
        self.cv.delete('selected')
        self.draw_suggestions()

    def copy_region(self):
        if self.image is not None and self.selection:
            self.region_clipboard = (self.image_key, self.w, self.h, self.selection)

    def paste_region(self):
        if self.image is None or self.region_clipboard is None:
            return
        source, width, height, box = self.region_clipboard
        x1,y1,x2,y2 = box
        w,h = min(self.w, (x2-x1)*self.w/width), min(self.h, (y2-y1)*self.h/height)
        if w < 1 or h < 1:
            return
        point = self.cv.image_point(QPointF(self.cv.mapFromGlobal(QCursor.pos())))
        if self.over_image(point.x(), point.y()):
            left, top = point.x()-w/2, point.y()-h/2
        else:
            shift = 8/self.cv.scale() if source == self.image_key else 0
            left, top = x1*self.w/width+shift, y1*self.h/height+shift
        left = max(0, min(self.w-w, left))
        top = max(0, min(self.h-h, top))
        self.selection = (left, top, left+w, top+h)
        cx, cy = left+w/2, top+h/2
        index = len(self.suggestions)
        if self.suggestions:
            nearest = min(range(len(self.suggestions)), key=lambda i: (
                abs((self.suggestions[i][0]+self.suggestions[i][2])/2-cx),
                abs((self.suggestions[i][1]+self.suggestions[i][3])/2-cy)))
            other = self.suggestions[nearest]
            index = nearest + int(cy >= (other[1]+other[3])/2)
        self.suggestions.insert(index, self.selection)
        self.selection_locked = False
        self.selection_candidate = index
        self.draw_suggestions()
        self.draw_selection()

    def draw_selection(self):
        self.cv.delete('selected')
        if not self.show_regions:
            return
        x1,y1,x2,y2=self.selection
        self.cv.create_rectangle(x1,y1,x2,y2,outline='cyan',width=2,tags='selected')
        if self.selection_locked:
            return
        for x,y in [(x1,y1),(x2,y1),(x1,y2),(x2,y2)]:
            self.cv.create_rectangle(x-3,y-3,x+3,y+3,fill='cyan',outline='cyan',tags='selected')

    def original_boxes(self):
        width, height = self.image.size
        return [[round(x1*width/self.w), round(y1*height/self.h),
                 round(x2*width/self.w), round(y2*height/self.h)]
                for x1,y1,x2,y2 in self.suggestions
                if x2-x1 >= 1 and y2-y1 >= 1]

    def ordered_boxes(self, boxes, order):
        vertical = order in (0, 1)
        axis = 0 if vertical else 1
        sizes = sorted(box[axis+2]-box[axis] for box in boxes)
        tolerance = sizes[len(sizes)//2]*.58
        groups = []
        def center(box, dim):
            return (box[dim]+box[dim+2])/2
        for box in sorted(boxes,key=lambda box:center(box,axis)):
            value = center(box,axis)
            if not groups or abs(value-center(groups[-1][0],axis))>tolerance:
                groups.append([])
            groups[-1].append(box)
        if order == 0:
            groups.reverse()
        return [box for group in groups for box in
                sorted(group,key=lambda box:center(box,1-axis),reverse=order==3)]

    def match_transcription(self):
        boxes = self.original_boxes() if self.image is not None else []
        if not boxes:
            self.messages.showinfo('匹配释文','请先切分当前页的单字区域。')
            return
        dialog = QDialog(self.root)
        dialog.setWindowTitle('匹配本页释文')
        layout = QVBoxLayout(dialog)
        form = QFormLayout()
        layout.addLayout(form)
        order = QComboBox()
        order.addItems(['竖排：右列到左列','竖排：左列到右列',
                        '横排：从左到右','横排：从右到左'])
        order.setCurrentIndex(self.reading_order)
        form.addRow('阅读顺序',order)
        content = QPlainTextEdit()
        content.setPlaceholderText(f'粘贴本页原字（{len(boxes)} 字）')
        layout.addWidget(content)
        ignore_punctuation = QCheckBox('忽略标点符号')
        ignore_punctuation.setChecked(True)
        layout.addWidget(ignore_punctuation)

        def matching_chars():
            return [char for char in content.toPlainText() if not char.isspace()
                    and not (ignore_punctuation.isChecked() and category(char).startswith('P'))]
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        def accept():
            chars = matching_chars()
            if len(chars) != len(boxes):
                self.messages.showerror('请核对释文',f'当前计入 {len(chars)} 字，需要 {len(boxes)} 字。',dialog)
                return
            if not all(is_han(char) or category(char).startswith('P') for char in chars):
                self.messages.showerror('请核对释文','请输入汉字或标点，空白会忽略。',dialog)
                return
            dialog.accept()
        buttons.accepted.connect(accept)
        if dialog.exec():
            self.reading_order = order.currentIndex()
            chars = matching_chars()
            ordered = self.ordered_boxes(boxes,self.reading_order)
            drafts = [{'text':char,'image':self.image_key,'box':box}
                      for char,box in zip(chars,ordered)]
            for item in drafts:
                self.transcription_drafts[(item['image'],tuple(item['box']))] = item['text']
            current = drafts[0]
            if self.selection is not None:
                selected_box = self.candidate_item(self.selection)['box']
                current = next((item for item in drafts if item['box']==selected_box),current)
            self.draw_saved()
            self.process_entries(drafts,current)

    def library_index(self):
        return self.library_browser.current_index

    def locate_example(self):
        index = self.library_index()
        if 0 <= index < len(self.items):
            self.show_rubbing()
            self.select_page(self.items[index]['image'])

    def process_char(self):
        index = self.library_index()
        if 0 <= index < len(self.items):
            item = self.items[index]
            self.process_entries([entry for entry in self.items if entry['image']==item['image']],item)

    def process_entries(self, entries, current):
        position = next(i for i,item in enumerate(entries) if item is current)
        sources = {}

        def load(index):
            item = entries[index]
            try:
                if item['image'] not in sources:
                    sources[item['image']] = self.read_image(item['image'])
            except (OSError,ValueError) as error:
                self.messages.showerror('无法打开原拓片',str(error))
                return None

            def apply(settings,png,text):
                key = item['image'],tuple(item['box'])
                self.transcription_drafts.pop(key,None)
                item.update(processing=settings,processed_png=png,text=text)
                if not any(item is saved for saved in self.items):
                    self.items.append(item)
                self.after_example_save()
            return sources[item['image']],item,apply

        first = load(position)
        if first is not None:
            RegionEditor(self.root,*first,position=position,count=len(entries),load=load,
                         is_saved=lambda item:any(item is entry for entry in self.items))

    def after_example_save(self):
        if self.image is not None:
            saved = [self.display_box(item) for item in self.saved_on_page()]
            self.suggestions = [box for box in self.suggestions if not any(self.overlaps(box,other) for other in saved)]
            stored = self.saved_splits.get(self.image_key, [])
            self.saved_splits[self.image_key] = [box for box in stored if not any(
                self.overlaps(self.display_box({'box':box}),other) for other in saved)]
            self.clear_selection()
            self.draw_suggestions()
            self.draw_saved()
        self.save()
        self.refresh()

    def remove_example(self, item):
        if self.messages.askyesno('删除字例',f"删除「{item['text']}」的这个字例？"):
            self.items = [entry for entry in self.items if entry is not item]
            self.draw_saved()
            self.save()
            self.refresh()

    def delete_char(self):
        checked = self.library_browser.selected_chars
        matches = [item for item in self.items if item['text'] in checked]
        if matches:
            count = len({item['text'] for item in matches})
            if not self.messages.askyesno('删除勾选字例',
                    f'删除勾选的 {count} 个字，共 {len(matches)} 个字例？搜索隐藏的勾选项也会包含在内。'):
                return
            self.items = [item for item in self.items if item['text'] not in checked]
            self.library_browser.selected_chars.clear()
            self.draw_saved()
            self.save()
            self.refresh()
            return
        index = self.library_index()
        if 0 <= index < len(self.items):
            self.remove_example(self.items[index])
        else:
            self.messages.showinfo('删除字例','请先勾选要删除的字，或点选一个字例。')

    def refresh(self):
        self.glyph_cache.clear()
        self.layout_tab.sync_works()
        self.layout_tab.refresh()
        self.library_browser.refresh()

    def glyph_image(self, item):
        if 'processed_png' in item:
            with Image.open(BytesIO(b64decode(item['processed_png']))) as processed:
                image = Image.new('L', processed.size, 255)
                image.paste(180, mask=processed.getchannel('A'))
                return image
        page = self.read_image(item['image'])
        crop = page.crop(tuple(item['box'])).convert('L')
        return ImageOps.invert(crop).point(lambda value: round(180+75*value/255))

    @staticmethod
    def example_key(item):
        return json.dumps([item['image'],item['box']],ensure_ascii=False,separators=(',',':'))

    def layout_works(self):
        return sorted({self.work_name(item['image']) for item in self.items})

    def layout_examples(self, char, work=''):
        candidates = [(item,self.work_name(item['image'])) for item in self.items if item['text']==char]
        preferred = [(item,owner) for item,owner in candidates if owner==work] if work else []
        return [(self.example_key(item),f"{owner} · "
                 f"{self.image_names.get(item['image'],Path(item['image']).name)} · "
                 f"{item['box'][0]},{item['box'][1]}")
                for item,owner in (preferred or candidates)]

    def preview_glyph(self, char, preferred='', work=''):
        key = (char,preferred,work)
        if key not in self.glyph_cache:
            choices = [item for item in self.items if item['text']==char]
            item = next((item for item in choices if self.example_key(item)==preferred),None)
            if item is None and work:
                item = next((item for item in choices if self.work_name(item['image'])==work),None)
            if item is None and choices:
                item = choices[0]
            graphic = None
            if item:
                try:
                    if 'processed_png' in item:
                        with Image.open(BytesIO(b64decode(item['processed_png']))) as image:
                            alpha = image.getchannel('A')
                    else:
                        alpha = self.read_library_source(item['image']).crop(tuple(item['box'])).convert('L')
                        alpha = alpha.point(lambda value: max(0, min(255, round((value-70)*255/185))))
                    alpha.thumbnail((600,600),Image.Resampling.LANCZOS)
                    image = Image.new('RGBA',alpha.size)
                    image.putalpha(alpha)
                    graphic = pixmap(image)
                except (OSError, ValueError):
                    pass
            self.glyph_cache[key] = graphic
        return self.glyph_cache[key]

    def export(self):
        if not self.project:
            self.messages.showinfo('导出字帖','请先打开一个项目。')
            return
        chars=self.layout_tab.chars()
        if not chars and not self.layout_tab.objects and not self.layout_tab.decorations:
            self.messages.showerror('提示','请输入练习文字，或插入页面内容。')
            return
        missing=list(dict.fromkeys(char for char in chars if not self.preview_glyph(char)))
        if missing and not self.layout_tab.fallback_font.isChecked():
            self.messages.showerror('缺少字例','请先收录，或启用「未匹配的字用系统字体」：'+'、'.join(missing))
            return
        try:
            design=self.layout_tab.design()
        except ValueError as error:
            self.messages.showerror('参数错误',str(error))
            return
        path,_=QFileDialog.getSaveFileName(self.root,'导出字帖',self.directory('exportDir'),'PDF (*.pdf)')
        if not path:
            return
        if not Path(path).suffix:
            path+='.pdf'
        try:
            self.write_layout_pdf(path,design)
        except (OSError,ValueError) as error:
            self.messages.showerror('导出失败',str(error))
            return
        self.remember_directory('exportDir',path)
        self.messages.showinfo('完成','PDF 已导出，请按实际大小打印。')

    def write_layout_pdf(self,path,design):
        _,width,height,_,pages=design
        target=QSaveFile(str(path))
        if not target.open(QIODevice.OpenModeFlag.WriteOnly):
            raise OSError(target.errorString())
        writer=QPdfWriter(target)
        writer.setResolution(600)
        paper=QPageSize(QSizeF(width,height),QPageSize.Unit.Millimeter,'',QPageSize.SizeMatchPolicy.ExactMatch)
        layout=QPageLayout(paper,QPageLayout.Orientation.Portrait,QMarginsF(),QPageLayout.Unit.Millimeter)
        if not writer.setPageLayout(layout):
            raise ValueError('无法设置 PDF 纸张尺寸。')
        painter=QPainter()
        if not painter.begin(writer):
            raise OSError('无法写入 PDF。')
        try:
            for page in range(len(pages)):
                if page and not writer.newPage():
                    raise OSError('无法创建 PDF 页面。')
                painter.save()
                painter.scale(writer.resolution()/25.4,writer.resolution()/25.4)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                self.layout_tab.paint_page(painter,design,page)
                painter.restore()
        finally:
            painter.end()
        del writer
        if not target.commit():
            raise OSError(target.errorString())


def main():
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Rubbing2Copybook.Desktop')
    application = QApplication(sys.argv)
    application.setWindowIcon(brush_icon())
    application.setStyleSheet(STYLE)
    guard = WheelGuard(application)
    application.installEventFilter(guard)
    dialog_titles = LightDialogTitles(application)
    application.installEventFilter(dialog_titles)
    root = QMainWindow()
    controller = App(root)
    root.setWindowFlag(Qt.WindowType.FramelessWindowHint)
    root.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    screen = application.screenAt(QCursor.pos()) or application.primaryScreen()
    if screen:
        geometry = screen.availableGeometry()
        root.move(geometry.center() - root.rect().center())
    root.show()
    return application.exec()


if __name__ == '__main__':
    main()
