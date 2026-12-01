from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QMenuBar
from .ui_reference.widgets.theme import apply_menu_theme


def install_menu(parent, app):
    bar = QMenuBar(parent)
    bar.setNativeMenuBar(False)
    menus = (
        ('文件', (
            ('新建项目', app.new, QKeySequence.StandardKey.New),
            ('打开项目', app.open, QKeySequence.StandardKey.Open),
            ('保存项目', app.save, QKeySequence.StandardKey.Save),
        )),
        ('编辑', (
            ('拓片', app.show_rubbing, None),
            ('排版', app.show_layout, None),
        )),
        ('字库', (
            ('查看字库', app.show_library, None),
        )),
    )
    for name, entries in menus:
        menu = bar.addMenu(name)
        apply_menu_theme(menu)
        for title, callback, shortcut in entries:
            action = menu.addAction(title)
            if shortcut is not None:
                action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(callback)
    return bar
