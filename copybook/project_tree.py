from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from PyQt6.QtCore import Qt, QPointF, QRectF
from PyQt6.QtGui import QColor, QCursor, QIcon, QPainter, QPixmap, QPen, QPainterPath
from PyQt6.QtWidgets import QMenu, QTreeWidget, QTreeWidgetItem, QAbstractItemView, QSplitter, QSplitterHandle, QStyledItemDelegate
from .icons import icon
from .ui_reference.widgets.theme import apply_menu_theme


def node(kind, name, key=None):
    return dict(id=uuid4().hex, kind=kind, name=name, key=key, children=[])


def walk(nodes):
    for entry in nodes:
        yield entry
        yield from walk(entry['children'])


class ProjectSplit(QSplitter):
    def createHandle(self):
        return SplitGrip(self.orientation(), self)


class SplitGrip(QSplitterHandle):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor('#899d91'))
        for offset in (-5,0,5):
            painter.drawEllipse(QPointF(self.width()/2,self.height()/2+offset),1.2,1.2)


def tree_icon(kind):
    pix = QPixmap(32,32)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor('#526c5d'), 2))
    p.setBrush(QColor('#dae8df'))
    if kind == 'collection':
        path = QPainterPath()
        path.moveTo(4,24); path.lineTo(4,8); path.lineTo(13,8)
        path.lineTo(16,12); path.lineTo(28,12); path.lineTo(27,24); path.closeSubpath()
        p.drawPath(path)
    elif kind == 'work':
        p.drawRoundedRect(QRectF(6,4,21,24),3,3)
        p.drawLine(11,6,11,26)
        p.drawLine(15,12,23,12)
        p.drawLine(15,17,23,17)
    else:
        p.drawRoundedRect(QRectF(4,6,24,20),3,3)
        p.drawEllipse(QRectF(19,9,4,4))
        path = QPainterPath()
        path.moveTo(6,22); path.lineTo(13,14); path.lineTo(22,24)
        p.drawPath(path)
    p.end()
    return QIcon(pix)


class NameDelegate(QStyledItemDelegate):
    def createEditor(self, parent, option, index):
        editor = super().createEditor(parent, option, index)
        editor.setFrame(False)
        editor.setStyleSheet('QLineEdit, QLineEdit:focus {border:0; border-radius:0; padding:0;'
                             'background:#fff; selection-background-color:#dce7df;'
                             'selection-color:#23482f;}')
        editor.setToolTip(index.data())
        editor.textChanged.connect(editor.setToolTip)
        return editor

    def updateEditorGeometry(self, editor, option, index):
        rect = option.rect.adjusted(3, 1, -2, -1)
        # Use the full row while editing so long names have more room.
        rect.setLeft(4)
        editor.setGeometry(rect)

    def setEditorData(self, editor, index):
        super().setEditorData(editor, index)
        editor.setCursorPosition(0)


class ProjectTree(QTreeWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.nodes = []
        self.clipboard = None
        self.icons = {kind:tree_icon(kind) for kind in ('collection','work','image')}
        self.setHeaderHidden(True)
        self.setMouseTracking(True)
        self.setItemDelegate(NameDelegate(self))
        self.setObjectName('projectTree')
        self.setMinimumWidth(155)
        self.setEditTriggers(QAbstractItemView.EditTrigger.SelectedClicked)
        self.setExpandsOnDoubleClick(False)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu_at)
        self.itemDoubleClicked.connect(self.open_item)
        self.itemChanged.connect(self.rename_item)

    def drawRow(self, painter, option, index):
        if self.selectionModel().isSelected(index):
            color = '#dce7df'
        elif self.indexAt(self.viewport().mapFromGlobal(QCursor.pos())) == index:
            color = '#e6eef5'
        else:
            color = None
        if color:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color))
            row = QRectF(0, option.rect.y(), self.viewport().width(), option.rect.height())
            painter.drawRoundedRect(row.adjusted(2, 1, -2, -1), 5, 5)
            painter.restore()
        super().drawRow(painter, option, index)

    def drawBranches(self, painter, rect, index):
        item = self.itemFromIndex(index)
        if not item or not item.childCount():
            return
        x,y = rect.right()-8,rect.center().y()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor('#526c5d'),1.5,join=Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(QColor('#526c5d'))
        path = QPainterPath()
        if item.isExpanded():
            path.moveTo(x-3,y-2); path.lineTo(x+3,y-2); path.lineTo(x,y+2)
        else:
            path.moveTo(x-2,y-3); path.lineTo(x+2,y); path.lineTo(x-2,y+3)
        path.closeSubpath()
        painter.drawPath(path)
        painter.restore()

    def load(self, entries):
        self.nodes = entries
        self.clipboard = None
        self.rebuild()

    def rebuild(self, selected=None):
        expanded = {key for key,item in getattr(self,'widgets',{}).items() if item.isExpanded()}
        selected = selected or (self.entry(self.currentItem()) or {}).get('id')
        self.blockSignals(True)
        try:
            self.clear()
            self.widgets = {}
            def add(entries, parent):
                for entry in entries:
                    item = QTreeWidgetItem(parent,[entry['name']])
                    item.setData(0,Qt.ItemDataRole.UserRole,entry['id'])
                    item.setIcon(0,self.icons[entry['kind']])
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                    self.widgets[entry['id']] = item
                    add(entry['children'],item)
                    item.setExpanded(entry['id'] in expanded or not expanded)
            add(self.nodes,self)
            item = self.widgets.get(selected)
            if item is not None:
                self.setCurrentItem(item)
                self.scrollToItem(item)
        finally:
            self.blockSignals(False)

    def entry(self,item):
        key = item.data(0,Qt.ItemDataRole.UserRole) if item else None
        return next((entry for entry in walk(self.nodes) if entry['id']==key),None)

    def locate(self, target, entries=None):
        entries = self.nodes if entries is None else entries
        for entry in entries:
            if entry['id']==target['id']:
                return entries
            found = self.locate(target,entry['children'])
            if found is not None:
                return found
        return None

    def destination(self, item, kind):
        while item:
            entry = self.entry(item)
            if ((entry['kind']=='collection' and kind!='image')
                    or (entry['kind']=='work' and kind=='image')):
                return entry['children']
            item = item.parent()
        return self.nodes if kind!='image' else None

    def new_entry(self,kind,item):
        siblings = self.destination(item,kind)
        prefix = '作品集' if kind=='collection' else '作品'
        used = {entry['name'] for entry in siblings}
        number = 1
        while f'{prefix}{number}' in used:
            number += 1
        entry = node(kind,f'{prefix}{number}')
        siblings.append(entry)
        self.changed(entry['id'])
        self.editItem(self.widgets[entry['id']],0)

    def add_images(self,keys):
        siblings = self.destination(self.currentItem(),'image')
        if siblings is None:
            destination = self.destination(self.currentItem(),'work')
            work = next((entry for entry in walk(destination) if entry['kind']=='work'), None)
            if work is None:
                work = node('work','作品1')
                destination.append(work)
            siblings = work['children']
        for key in keys:
            siblings.append(node('image',Path(key).name,key))
        self.rebuild(siblings[-1]['id'])

    def open_item(self,item,column):
        entry = self.entry(item)
        if entry['kind']=='image':
            self.app.show_rubbing()
            self.app.select_page(entry['key'])
        else:
            item.setExpanded(not item.isExpanded())

    def rename_item(self,item,column):
        entry = self.entry(item)
        name = item.text(0).strip()
        if entry is None:
            return
        if not name or name==entry['name']:
            if not name:
                self.rebuild(entry['id'])
            return
        entry['name']=name
        if entry['kind']=='image':
            self.app.update_rubbing_name(entry['key'],name,entry['id'])
        self.changed(entry['id'])

    def copy_entry(self,entry,move=False):
        self.clipboard = (entry if move else deepcopy(entry),move)

    def paste(self,item):
        if not self.clipboard:
            return
        original,move = self.clipboard
        siblings = self.destination(item,original['kind'])
        if siblings is None:
            self.app.messages.showinfo('粘贴拓片','请选择一个作品作为目标。')
            return
        if move:
            previous = self.locate(original)
            if previous is None or any(siblings is entry['children'] for entry in walk([original])):
                return
            previous.remove(original)
            entry = original
            self.clipboard = None
        else:
            entry = deepcopy(original)
            for value in walk([entry]):
                value['id'] = uuid4().hex
                if value['kind']=='image':
                    key = self.app.copy_rubbing(value['key'])
                    value['key'] = key
                    self.app.image_names[key] = value['name']
        siblings.append(entry)
        self.changed(entry['id'])

    def delete_entry(self,entry):
        if self.app.messages.askyesno('删除',f"删除「{entry['name']}」及其下的项目？"):
            siblings = self.locate(entry)
            siblings.remove(entry)
            remaining = {value['key'] for value in walk(self.nodes) if value['kind']=='image'}
            referenced = {item['image'] for item in self.app.items}
            for value in walk([entry]):
                key = value['key']
                if key and key not in remaining and key not in referenced:
                    self.app.images.pop(key,None)
                    self.app.image_names.pop(key,None)
            if self.app.image_key not in remaining:
                self.app.refresh_pages()
            self.changed()

    def changed(self,selected=None):
        self.rebuild(selected)
        self.app.refresh()
        self.app.update_page_buttons(select_current=False)
        self.app.save()

    def menu_at(self,point):
        if not self.app.project:
            return
        item = self.itemAt(point)
        entry = self.entry(item)
        menu = QMenu(self)
        apply_menu_theme(menu)
        menu.addAction(icon('import'),'导入拓片',self.app.import_image)
        if entry or self.clipboard:
            menu.addSeparator()
        self.setCurrentItem(item)
        if entry:
            menu.addAction(icon('copy'),'复制',lambda:self.copy_entry(entry))
            menu.addAction(icon('cut'),'剪切',lambda:self.copy_entry(entry,True))
            menu.addAction(icon('rename'),'重命名',lambda:self.editItem(item,0))
            menu.addAction(icon('delete'),'删除',lambda:self.delete_entry(entry))
        menu.addAction(icon('paste'),'粘贴',lambda:self.paste(item)).setEnabled(self.clipboard is not None)
        menu.exec(self.viewport().mapToGlobal(point))
