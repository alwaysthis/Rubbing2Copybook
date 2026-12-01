from PyQt6.QtCore import Qt, QPointF, QRectF
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QPixmap, QTextLayout, QTextOption


def paginate(text, capacity, breaks):
    pages = [[]]
    index = 0
    for char in text:
        if char.isspace():
            continue
        if index in breaks or len(pages[-1]) == capacity:
            pages.append([])
        index += 1
        pages[-1].append((str(index),char))
    if index in breaks and pages[-1]:
        pages.append([])
    return pages


def glyph_rect(cell, graphic, properties, default):
    scale = float(properties.get('scale',default))/100
    extent = cell.width()*scale
    width,height = (graphic.width(),graphic.height()) if graphic else (1,1)
    ratio = extent/max(width,height)
    width,height = width*ratio,height*ratio
    alignment = properties.get('align','center')
    inset = {'left':0,'center':(cell.width()-width)/2,'right':cell.width()-width}[alignment]
    return QRectF(cell.x()+inset+properties.get('dx',0),
                  cell.y()+(cell.height()-height)/2+properties.get('dy',0),width,height)


def ink(painter, rect, graphic, color, bold=False):
    surface = QPixmap(graphic.size())
    surface.fill(Qt.GlobalColor.transparent)
    with QPainter(surface) as brush:
        brush.drawPixmap(0,0,graphic)
        brush.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        brush.fillRect(surface.rect(),QColor(color))
    if bold:
        painter.drawPixmap(rect.translated(.23,0),surface,QRectF(surface.rect()))
    painter.drawPixmap(rect,surface,QRectF(surface.rect()))


def paint_text(painter, rect, style, glyph=None, priority='', fallback='#26352f'):
    text = style.get('text','')
    color = style.get('color',fallback)
    points = float(style.get('size',12))*25.4/72
    if style.get('font')=='字库' and glyph:
        y = rect.y()
        spacing = float(style.get('spacing',0))
        line_advance = max(points*.6,points*1.3+float(style.get('line_spacing',0)))
        for line in text.splitlines():
            x = rect.x()
            for character in line:
                if x+points > rect.right():
                    x = rect.x()
                    y += line_advance
                if not character.isspace():
                    graphic = glyph(character,'',priority)
                    cell = QRectF(x,y,points,points)
                    if graphic:
                        ink(painter,glyph_rect(cell,graphic,{},100),graphic,color,style.get('bold',False))
                    else:
                        paint_text(painter,cell,dict(text=character,size=style.get('size',12),color=color))
                x += max(.3,points+spacing)
            y += line_advance
        return
    # Use an enlarged coordinate space to keep fractional point sizes and spacing.
    painter.save()
    painter.translate(rect.topLeft())
    painter.scale(.1,.1)
    font = QFont(style.get('font','Microsoft YaHei'))
    font.setPixelSize(max(1,round(points*10)))
    font.setBold(style.get('bold',False))
    font.setItalic(style.get('italic',False))
    font.setUnderline(style.get('underline',False))
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,float(style.get('spacing',0))*10)
    painter.setFont(font)
    painter.setPen(QColor(color))
    y=0.0
    width=rect.width()*10
    height=rect.height()*10
    extra=float(style.get('line_spacing',0))*10
    align=style.get('align','left')
    for paragraph in text.splitlines():
        layout=QTextLayout(paragraph or ' ',font)
        options=QTextOption()
        options.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout.setTextOption(options)
        layout.beginLayout()
        while True:
            line=layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(width)
            remaining=max(0,width-line.naturalTextWidth())
            x=remaining if align=='right' else remaining/2 if align=='center' else 0
            line.setPosition(QPointF(x,y))
            y+=max(1,line.height()+extra)
        layout.endLayout()
        layout.draw(painter,QPointF())
        if y>=height:
            break
    painter.restore()
