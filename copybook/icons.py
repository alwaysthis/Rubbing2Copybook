from functools import lru_cache

from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

PATHS = {
    'eye': '<path d="M2 12s4-6 10-6 10 6 10 6-4 6-10 6S2 12 2 12z"/><circle cx="12" cy="12" r="2.5"/>',
    'new_collection': '<path d="M3 19V6h7l3 3h8v10zM13 14h5m-2.5-2.5v5"/>',
    'new_work': '<path d="M5 3h14v18H5zM8 3v18m3-9h5m-2.5-2.5v5"/>',
    'undo': '<path d="m9 4-6 6 6 6M3 10h11a7 7 0 0 1 7 7v3"/>',
    'redo': '<path d="m15 4 6 6-6 6M21 10H10a7 7 0 0 0-7 7v3"/>',
    'pointer': '<path d="M5 3l14 10-7 1-3 7z"/>',
    'rectangle': '<rect x="4" y="5" width="16" height="14" rx="1" stroke-dasharray="3 2"/>',
    'lasso': '<path d="M8 16C-2 15 3 3 12 4c9 0 13 8 6 11-6 3-15-1-11 3 2 2 6 2 8 2"/>',
    'delete': '<path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"/>',
    'copy': '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 5V4H4v12h1"/>',
    'paste': '<path d="M8 5H5v16h14V5h-3"/><rect x="8" y="3" width="8" height="5" rx="1"/>',
    'cut': '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="m8 8 12 12M8 16 20 4"/>',
    'rename': '<path d="m4 16 12-12 4 4L8 20H4zM14 6l4 4"/>',
    'import': '<path d="M4 13v7h16v-7M12 3v12m-4-4 4 4 4-4"/>',
    'dots': '<g fill="#42564b" stroke="none"><circle cx="5" cy="12" r="1.8"/><circle cx="12" cy="12" r="1.8"/><circle cx="19" cy="12" r="1.8"/></g>',
}


@lru_cache
def icon(key):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           '<g fill="none" stroke="#42564b" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
           + PATHS[key] + '</g></svg>')
    result = QIcon()
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    for size in (16, 24, 32, 48):
        surface = QPixmap(size,size)
        surface.fill(Qt.GlobalColor.transparent)
        painter = QPainter(surface)
        renderer.render(painter)
        painter.end()
        result.addPixmap(surface)
    return result
