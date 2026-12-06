"""Графические элементы сцены: BlockItem (все типы фигур), ArrowItem.

BlockItem — один QGraphicsItem, который в зависимости от type рисует
прямоугольник / ромб / овал / параллелограмм / шестиугольник / круг /
подпрограмму (с боковыми полосами). x,y в оригинале — ЦЕНТР блока,
у QGraphicsItem — левый-верх; конвертируем в boundingRect.

Connector — маленькая точка-маркер на стороне блока, не QGraphicsItem
(рисуется внутри BlockItem.paint). Хранится только индекс 0..3.

ArrowItem — полилиния с наконечником, от (block, connector_index) к
(block, connector_index). Поддерживает ручную правку узлов, но из JSON
берёт готовый список nodes. Подпись 'да'/'нет' и т.п. — через label.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from PySide6.QtCore import QRectF, QPointF, Qt
from PySide6.QtGui import (
    QPainter, QPainterPath, QPen, QBrush, QColor, QPolygonF, QFont,
    QFontMetrics, QTransform,
)
from PySide6.QtWidgets import (
    QGraphicsItem, QGraphicsPathItem, QGraphicsObject,
)

from theme import (
    GRID_SIZE, theme,
    BLOCK_TYPE, CONDITION_TYPE, BEGIN_END_TYPE, PROCEDURE_TYPE,
    IN_OUT_TYPE, DISPLAY_TYPE, FOR_LOOP_TYPE,
    FOR_LOOP_BEGIN_TYPE, FOR_LOOP_END_TYPE, LABEL_TYPE, TEXT_TYPE,
    ALL_BLOCK_TYPES,
    TOP_CONNECTOR, RIGHT_CONNECTOR, BOTTOM_CONNECTOR, LEFT_CONNECTOR,
    CONNECTOR_VEC, DEFAULT_SIZES,
)

IN_OUT_DX = 20       # оригинал: const IN_OUT_DX=20
PROCEDURE_DX = 8     # const PROCEDURE_DX=8
FOR_LOOP_DX = 20     # const FOR_LOOP_DX=20
CONNECTION_RADIUS = 5       # радиус видимого порта (только при hover)
CONNECTION_HIT_RADIUS = 12  # hit-радиус для клика по порту
BLOCK_LINE_WIDTH = 2        # const BLOCK_LINE_WIDTH=2
ARROW_WIDTH = 1             # const ARROW_WIDTH=1
RESIZE_HANDLE_SIZE = 6      # размер ручки ресайза
RESIZE_HIT_SIZE = 10        # hit-зона ручки ресайза


def snap(value: float, grid: int = GRID_SIZE) -> int:
    """Оригинал: Math.floor((value+GRID_SIZE/2)/GRID_SIZE)*GRID_SIZE"""
    return ((int(value) + grid // 2) // grid) * grid


# ----------------------------------------------------------------------
# BlockItem
# ----------------------------------------------------------------------

class BlockItem(QGraphicsObject):
    """Один блок. x,y = ЦЕНТР (как в оригинале). width/height = полный размер."""

    def __init__(
        self,
        x: float, y: float,
        text: str,
        width: float, height: float,
        type: str = BLOCK_TYPE,
        font_size: int = 14,
        is_bold: bool = False,
        is_italic: bool = False,
        text_align: str = "center",
        labels_position: int = 1,
        block_id: Optional[str] = None,
    ):
        super().__init__()
        self._x = float(x)
        self._y = float(y)
        self._w = float(width)
        self._h = float(height)
        self._type = type
        self._text = text
        self._font_size = font_size
        self._is_bold = is_bold
        self._is_italic = is_italic
        self._text_align = text_align if text_align in ("center", "left") else "center"
        if type == TEXT_TYPE:
            self._text_align = "left"
        self._labels_position = labels_position
        self._id = block_id  # для связи через connectors, не обязателен

        # Флаги взаимодействия
        self.setFlag(QGraphicsItem.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)
        # Без DeviceCoordinateCache — он даёт визуальные артефакты при изменении
        # выделения и при нажатии на кнопки тулбара (кэш устаревает).

        # Состояние UI
        self._hover_port: Optional[int] = None   # конкретный подсвеченный порт
        self._show_ports: bool = False           # показывать ли порты (hover на блоке)
        self._hovered: bool = False              # курсор над блоком
        self._resize_handle: Optional[str] = None  # активная ручка ресайза при drag
        self._resizing: bool = False             # True во время drag-ресайза
        self._resize_orig: Optional[tuple] = None  # исходный (left, top, right, bottom)

        # Позиция QGraphicsItem = левый-верх. У оригинала x,y = центр.
        self.setPos(self._x - self._w / 2, self._y - self._h / 2)

    # --- геометрия -----------------------------------------------------
    @property
    def center_x(self) -> float:
        return self._x

    @property
    def center_y(self) -> float:
        return self._y

    @property
    def width(self) -> float:
        return self._w

    @property
    def height(self) -> float:
        return self._h

    @property
    def block_type(self) -> str:
        return self._type

    @property
    def text(self) -> str:
        return self._text

    @property
    def font_size(self) -> int:
        return self._font_size

    @property
    def is_bold(self) -> bool:
        return self._is_bold

    @property
    def is_italic(self) -> bool:
        return self._is_italic

    @property
    def text_align(self) -> str:
        return self._text_align

    @property
    def labels_position(self) -> int:
        return self._labels_position

    @property
    def block_id(self) -> str:
        return self._id if self._id else f"block_{id(self)}"

    def left(self) -> float:   return self._x - self._w / 2
    def right(self) -> float:  return self._x + self._w / 2
    def top(self) -> float:    return self._y - self._h / 2
    def bottom(self) -> float: return self._y + self._h / 2

    def set_center(self, x: float, y: float):
        """Переместить центр блока (x,y — центр, snap к сетке)."""
        self._x = snap(x)
        self._y = snap(y)
        self.setPos(self._x - self._w / 2, self._y - self._h / 2)

    def set_size(self, w: float, h: float):
        self._w = float(w)
        self._h = float(h)
        self.setPos(self._x - self._w / 2, self._y - self._h / 2)
        self.prepareGeometryChange()
        self.update()

    def set_text(self, text: str):
        self._text = text
        self.update()

    def set_type(self, new_type: str):
        self._type = new_type
        if new_type == TEXT_TYPE:
            self._text_align = "left"
        self.prepareGeometryChange()
        self.update()

    def set_font(self, size: int = None, bold: bool = None, italic: bool = None):
        if size is not None:
            self._font_size = max(6, min(24, size))
        if bold is not None:
            self._is_bold = bold
        if italic is not None:
            self._is_italic = italic
        self.update()

    # --- коннекторы ----------------------------------------------------
    def connector_pos(self, side: int) -> QPointF:
        """Координата (в координатах сцены) точки входа/выхода на стороне side.

        Лежит НА ГРАНИЦЕ блока — для hit-теста портов и маршрутизации.
        """
        dx, dy = CONNECTOR_VEC[side]
        cx = self._x + self._w * dx
        cy = self._y + self._h * dy
        return QPointF(cx, cy)

    def center_pos(self) -> QPointF:
        """Центр блока — для отрисовки стрелки «изнутри блока» без зазора."""
        return QPointF(self._x, self._y)

    def port_at(self, scene_pos: QPointF):
        """Вернуть индекс стороны (0..3), если scene_pos около порта этого блока.
        Иначе None. Используется для drag-соединения блоков.
        """
        for side in (TOP_CONNECTOR, RIGHT_CONNECTOR, BOTTOM_CONNECTOR, LEFT_CONNECTOR):
            p = self.connector_pos(side)
            dx = scene_pos.x() - p.x()
            dy = scene_pos.y() - p.y()
            if dx * dx + dy * dy <= CONNECTION_HIT_RADIUS * CONNECTION_HIT_RADIUS:
                return side
        return None

    def set_hover_port(self, side):
        """Подсветить порт (для hover). side=None — снять."""
        if getattr(self, "_hover_port", None) == side:
            return
        self._hover_port = side
        self.update()

    def set_show_ports(self, show: bool):
        """Показать/скрыть все порты (при hover на блоке)."""
        if self._show_ports != show:
            self._show_ports = show
            self.update()

    def hoverEnterEvent(self, event):
        self._hovered = True
        self.set_show_ports(True)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event):
        self._hovered = False
        self._hover_port = None
        self.set_show_ports(False)
        super().hoverLeaveEvent(event)

    # --- bounding rect -------------------------------------------------
    def boundingRect(self) -> QRectF:
        # Хватает для ручек ресайза и портов (порты на границе, не выступают)
        margin = max(RESIZE_HANDLE_SIZE, CONNECTION_HIT_RADIUS) + 2
        return QRectF(-margin, -margin, self._w + 2 * margin, self._h + 2 * margin)

    # --- отрисовка -----------------------------------------------------
    def _shape_path(self) -> QPainterPath:
        """Путь фигуры в локальных координатах (0..w, 0..h)."""
        w, h = self._w, self._h
        p = QPainterPath()
        t = self._type

        if t == BLOCK_TYPE or t == TEXT_TYPE:
            p.addRect(0, 0, w, h)

        elif t == PROCEDURE_TYPE:
            p.addRect(0, 0, w, h)
            # боковые полосы рисуются отдельно в paint, в путь не добавляем

        elif t == CONDITION_TYPE:
            # ромб через 4 точки: top-center, right-center, bottom-center, left-center
            cx, cy = w / 2, h / 2
            poly = QPolygonF([QPointF(cx, 0), QPointF(w, cy),
                              QPointF(cx, h), QPointF(0, cy)])
            p.addPolygon(poly)
            p.closeSubpath()

        elif t == BEGIN_END_TYPE:
            # stadium: прямоугольник со скругл. торцами, радиус = h/2 (если w>h)
            r = min(h / 2, 2 * GRID_SIZE)
            p.addRoundedRect(0, 0, w, h, r, r)

        elif t == IN_OUT_TYPE or t == DISPLAY_TYPE:
            # параллелограмм: наклон IN_OUT_DX=20 на каждой стороне
            dx = IN_OUT_DX
            if t == DISPLAY_TYPE:
                dx = IN_OUT_DX  # в оригинале тот же dx
            poly = QPolygonF([
                QPointF(dx, 0), QPointF(w, 0),
                QPointF(w - dx, h), QPointF(0, h),
            ])
            p.addPolygon(poly)
            p.closeSubpath()

        elif t == FOR_LOOP_TYPE or t == FOR_LOOP_BEGIN_TYPE or t == FOR_LOOP_END_TYPE:
            # шестиугольник: боковые стороны утоплены на FOR_LOOP_DX
            dx = FOR_LOOP_DX
            poly = QPolygonF([
                QPointF(dx, 0), QPointF(w - dx, 0),
                QPointF(w, h / 2),
                QPointF(w - dx, h), QPointF(dx, h),
                QPointF(0, h / 2),
            ])
            p.addPolygon(poly)
            p.closeSubpath()

        elif t == LABEL_TYPE:
            # круг радиусом min(w,h)/2
            r = min(w, h) / 2
            p.addEllipse(w / 2 - r, h / 2 - r, 2 * r, 2 * r)

        else:
            p.addRect(0, 0, w, h)

        return p

    def paint(self, painter: QPainter, option, widget=None):
        th = theme()
        painter.setRenderHint(QPainter.Antialiasing, True)

        # Заливка и обводка
        fill = QBrush(th.block_background)
        pen = QPen(th.block_line, BLOCK_LINE_WIDTH)
        if self.isSelected():
            pen.setColor(th.active_block)
            pen.setWidth(BLOCK_LINE_WIDTH + 1)

        painter.setBrush(fill)
        painter.setPen(pen)
        path = self._shape_path()
        if self._type == TEXT_TYPE:
            # Текст-комментарий: без рамки, без заливки
            painter.setBrush(Qt.NoBrush)
            painter.setPen(Qt.NoPen)
            painter.drawPath(path)
        else:
            painter.drawPath(path)

        # Подпрограмма: две боковые полосы
        if self._type == PROCEDURE_TYPE:
            painter.setPen(QPen(th.block_line, BLOCK_LINE_WIDTH))
            x1 = PROCEDURE_DX
            x2 = self._w - PROCEDURE_DX
            painter.drawLine(QPointF(x1, 0), QPointF(x1, self._h))
            painter.drawLine(QPointF(x2, 0), QPointF(x2, self._h))

        # Коннекторы (4 точки). Рисуем ТОЛЬКО при hover на блоке или на конкретном порту.
        # По умолчанию портов не видно — как требует пользователь.
        show = self._show_ports or self._hover_port is not None or self.isSelected()
        if show:
            for side in (TOP_CONNECTOR, RIGHT_CONNECTOR, BOTTOM_CONNECTOR, LEFT_CONNECTOR):
                dx, dy = CONNECTOR_VEC[side]
                cx = self._w / 2 + self._w * dx / 2
                cy = self._h / 2 + self._h * dy / 2
                hovered = (self._hover_port == side)
                r = CONNECTION_RADIUS + (2 if hovered else 0)
                col = th.active_block if hovered else QColor("#2196f3")
                painter.setBrush(QBrush(col))
                painter.setPen(QPen(QColor("#ffffff"), 1))
                painter.drawEllipse(QPointF(cx, cy), r, r)

        # Ручки ресайза — только если блок выделен
        if self.isSelected():
            self._draw_resize_handles(painter, th)

        # Подписи «да»/«нет» у сторон условия — берутся из выходящих стрелок
        if self._type == "Условие" and self.scene():
            self._draw_condition_labels(painter, th)

        # Текст
        painter.setPen(QPen(th.text_color))
        font = th.block_font(self._font_size, self._is_bold, self._is_italic)
        painter.setFont(font)
        fm = QFontMetrics(font)
        # Многострочный текст: делим по \n
        lines = self._text.split("\n")
        line_h = fm.lineSpacing()
        total_h = line_h * len(lines)
        start_y = self._h / 2 - total_h / 2 + fm.ascent()
        for i, line in enumerate(lines):
            if self._text_align == "center":
                tw = fm.horizontalAdvance(line)
                tx = self._w / 2 - tw / 2
            else:
                # left-align с учётом смещения для подпрограмм, циклов, ввода/вывода
                offset = GRID_SIZE
                if self._type == PROCEDURE_TYPE:
                    offset += PROCEDURE_DX
                elif self._type in (FOR_LOOP_TYPE, FOR_LOOP_BEGIN_TYPE, FOR_LOOP_END_TYPE):
                    offset += FOR_LOOP_DX // 2
                elif self._type in (IN_OUT_TYPE, DISPLAY_TYPE):
                    offset += IN_OUT_DX
                tx = offset
            painter.drawText(QPointF(tx, start_y + i * line_h), line)

    # --- сериализация в родной JSON-формат оригинала -------------------
    def to_dict(self) -> dict:
        return {
            "x": int(self._x),
            "y": int(self._y),
            "text": self._text,
            "width": int(self._w),
            "height": int(self._h),
            "type": self._type,
            "isMenuBlock": False,
            "fontSize": self._font_size,
            "textHeight": self._font_size,
            "isBold": self._is_bold,
            "isItalic": self._is_italic,
            "textAlign": self._text_align,
            "labelsPosition": self._labels_position,
        }

    @staticmethod
    def from_dict(d: dict) -> "BlockItem":
        # Принимаем как русский ('Блок'), так и английский алиас ('process') —
        # чтобы AI-сгенерённый JSON тоже шёл.
        type_str = d.get("type", BLOCK_TYPE)
        type_str = _normalize_type(type_str)
        return BlockItem(
            x=d.get("x", 100), y=d.get("y", 100),
            text=d.get("text", ""),
            width=d.get("width", DEFAULT_SIZES[type_str][0]),
            height=d.get("height", DEFAULT_SIZES[type_str][1]),
            type=type_str,
            font_size=d.get("fontSize", 14),
            is_bold=d.get("isBold", False),
            is_italic=d.get("isItalic", False),
            text_align=d.get("textAlign", "center"),
            labels_position=d.get("labelsPosition", 1),
            block_id=d.get("id", None),
        )

    def _draw_condition_labels(self, painter: QPainter, th):
        """Рисует подписи «да»/«нет» у сторон условия.

        Берёт labels из выходящих стрелок этого блока.
        Подпись рисуется рядом со стороной выхода, на внешней стороне блока.
        """
        from PySide6.QtCore import QRectF
        # Найти все стрелки, исходящие из этого блока, и их labels по сторонам
        labels_by_side = {}
        for a in self.scene().arrows():
            if a.start_block is self and a.label():
                labels_by_side[a.start_side] = a.label()
        if not labels_by_side:
            return
        painter.setPen(QPen(th.text_color))
        font = th.block_font(11)
        painter.setFont(font)
        from PySide6.QtGui import QFontMetrics
        fm = QFontMetrics(font)
        w, h = self._w, self._h
        # Сторона → смещение подписи от центра блока (вне блока)
        side_offsets = {
            TOP_CONNECTOR:    (0, -h/2 - 14),    # сверху
            RIGHT_CONNECTOR:  (w/2 + 8, 0),       # справа
            BOTTOM_CONNECTOR: (0, h/2 + 14),     # снизу
            LEFT_CONNECTOR:   (-w/2 - 8, 0),      # слева
        }
        for side, label_text in labels_by_side.items():
            dx, dy = side_offsets[side]
            cx = w / 2 + dx
            cy = h / 2 + dy
            tw = fm.horizontalAdvance(label_text)
            # Рисуем с маленьким белым фоном для читаемости
            painter.setBrush(QBrush(QColor(255, 255, 255, 200)))
            painter.setPen(Qt.NoPen)
            painter.drawRect(QRectF(cx - tw/2 - 3, cy - fm.ascent()/2 - 1, tw + 6, fm.height() + 2))
            painter.setPen(QPen(th.text_color))
            painter.drawText(QPointF(cx - tw/2, cy + fm.ascent()/2), label_text)
    # 8 ручек: 4 угла + 4 середины сторон
    _HANDLE_NAMES = ["tl", "t", "tr", "r", "br", "b", "bl", "l"]

    def _handle_positions(self) -> dict:
        """Координаты ручек в локальных координатах (0..w, 0..h)."""
        w, h = self._w, self._h
        return {
            "tl": QPointF(0, 0),     "t": QPointF(w/2, 0),   "tr": QPointF(w, 0),
            "r":  QPointF(w, h/2),   "br": QPointF(w, h),    "b":  QPointF(w/2, h),
            "bl": QPointF(0, h),     "l":  QPointF(0, h/2),
        }

    def _draw_resize_handles(self, painter: QPainter, th):
        hs = RESIZE_HANDLE_SIZE
        for name, pt in self._handle_positions().items():
            rect = QRectF(pt.x() - hs/2, pt.y() - hs/2, hs, hs)
            painter.setBrush(QBrush(QColor("#2196f3")))
            painter.setPen(QPen(QColor("#ffffff"), 1))
            painter.drawRect(rect)

    def handle_at(self, scene_pos: QPointF):
        """Если scene_pos около ручки — вернуть имя ручки ('tl', 't', ...). Иначе None."""
        local = self.mapFromScene(scene_pos)
        for name, pt in self._handle_positions().items():
            dx = local.x() - pt.x()
            dy = local.y() - pt.y()
            if dx*dx + dy*dy <= RESIZE_HIT_SIZE * RESIZE_HIT_SIZE:
                return name
        return None

    def begin_resize(self, handle: str):
        """Запомнить исходный прямоугольник перед началом drag-ресайза.
        Запоминаем в scene-координатах, чтобы избежать кумулятивной ошибки
        от snap и от работы в локальных координатах меняющегося блока.
        """
        self._resizing = True
        self._resize_orig = (self.left(), self.top(), self.right(), self.bottom())
        # Временно отключить movable, чтобы базовый класс не двигал блок
        self.setFlag(QGraphicsItem.ItemIsMovable, False)

    def end_resize(self):
        self._resizing = False
        self._resize_orig = None
        self.setFlag(QGraphicsItem.ItemIsMovable, True)

    def resize_with_handle(self, handle: str, scene_pos: QPointF):
        """Изменить размер блока, таща за ручку handle.

        Работает в scene-координатах от ИСХОДНОГО прямоугольника,
        а не от текущего. Это убирает кумулятивную ошибку и «прыжки» блока.
        Snap применяется только к финальным границам, не к центру.
        """
        if not getattr(self, "_resize_orig", None):
            return
        orig_left, orig_top, orig_right, orig_bottom = self._resize_orig

        # Snap позиции мыши к сетке (только границы, не центр)
        sx = snap(scene_pos.x())
        sy = snap(scene_pos.y())

        new_left = orig_left
        new_right = orig_right
        new_top = orig_top
        new_bottom = orig_bottom

        # Минимум 20px (RESIZE_DISTANCE)
        MIN = 20
        if "l" in handle:
            new_left = min(sx, orig_right - MIN)
        if "r" in handle:
            new_right = max(sx, orig_left + MIN)
        if "t" in handle:
            new_top = min(sy, orig_bottom - MIN)
        if "b" in handle:
            new_bottom = max(sy, orig_top + MIN)

        new_w = new_right - new_left
        new_h = new_bottom - new_top

        # Для LABEL_TYPE (круг) — сохранить пропорцию: взять max размера
        if self._type == LABEL_TYPE:
            s = max(new_w, new_h)
            cx = (orig_left + orig_right) / 2
            cy = (orig_top + orig_bottom) / 2
            new_left = cx - s/2
            new_right = cx + s/2
            new_top = cy - s/2
            new_bottom = cy + s/2
            new_w = s
            new_h = s

        new_cx = (new_left + new_right) / 2
        new_cy = (new_top + new_bottom) / 2

        self.prepareGeometryChange()
        self._w = float(new_w)
        self._h = float(new_h)
        self._x = new_cx
        self._y = new_cy
        # Установить позицию напрямую, itemChange проигнорирует из-за _resizing
        self.setPos(self._x - self._w / 2, self._y - self._h / 2)
        self.update()

        if self.scene():
            for a in self.scene().arrows():
                if a.start_block is self or a.end_block is self:
                    a.update_ends()

    def itemChange(self, change, value):
        # Во время drag-ресайза — ничего не делаем, размер уже установлен в resize_with_handle
        if getattr(self, "_resizing", False):
            return super().itemChange(change, value)
        # Snap к сетке при перемещении
        if change == QGraphicsItem.ItemPositionChange and self.scene():
            new_x = value.x()
            new_y = value.y()
            center_x = new_x + self._w / 2
            center_y = new_y + self._h / 2
            self._x = snap(center_x)
            self._y = snap(center_y)
            return QPointF(self._x - self._w / 2, self._y - self._h / 2)
        if change == QGraphicsItem.ItemPositionHasChanged and self.scene():
            for a in self.scene().arrows():
                if a.start_block is self or a.end_block is self:
                    a.update_ends()
        return super().itemChange(change, value)


# ----------------------------------------------------------------------
# Тип-нормализация: английские алиасы (AI/Mermaid) -> русские имена
# ----------------------------------------------------------------------

_TYPE_ALIASES = {
    "block": BLOCK_TYPE, "process": BLOCK_TYPE, "action": BLOCK_TYPE,
    "rectangle": BLOCK_TYPE, "rect": BLOCK_TYPE,
    "condition": CONDITION_TYPE, "decision": CONDITION_TYPE,
    "if": CONDITION_TYPE, "diamond": CONDITION_TYPE,
    "begin": BEGIN_END_TYPE, "end": BEGIN_END_TYPE,
    "start": BEGIN_END_TYPE, "terminal": BEGIN_END_TYPE,
    "begin_end": BEGIN_END_TYPE, "stadium": BEGIN_END_TYPE,
    "procedure": PROCEDURE_TYPE, "subroutine": PROCEDURE_TYPE,
    "sub": PROCEDURE_TYPE,
    "in_out": IN_OUT_TYPE, "input": IN_OUT_TYPE, "output": IN_OUT_TYPE,
    "io": IN_OUT_TYPE, "parallelogram": IN_OUT_TYPE,
    "display": DISPLAY_TYPE, "screen": DISPLAY_TYPE,
    "for": FOR_LOOP_TYPE, "for_loop": FOR_LOOP_TYPE, "loop": FOR_LOOP_TYPE,
    "for_begin": FOR_LOOP_BEGIN_TYPE, "for_end": FOR_LOOP_END_TYPE,
    "label": LABEL_TYPE, "ref": LABEL_TYPE, "reference": LABEL_TYPE,
    "text": TEXT_TYPE, "comment": TEXT_TYPE,
}

def _normalize_type(s: str) -> str:
    if not isinstance(s, str):
        return BLOCK_TYPE
    if s in ALL_BLOCK_TYPES_VALUES:
        return s
    key = s.strip().lower().replace(" ", "_")
    return _TYPE_ALIASES.get(key, BLOCK_TYPE)

ALL_BLOCK_TYPES_VALUES = set(ALL_BLOCK_TYPES)


# ----------------------------------------------------------------------
# ArrowItem — соединитель со стрелкой
# ----------------------------------------------------------------------

class ArrowItem(QGraphicsPathItem):
    """Полилиния с наконечником. points: список QPointF в координатах сцены.

    side_from / side_to — индексы коннекторов 0..3 (top/right/bottom/left).
    Позволяет условию иметь 'да' снизу, 'нет' слева и т.п.
    """

    def __init__(
        self,
        start_block: BlockItem, start_side: int,
        end_block: BlockItem, end_side: int,
        points: List[QPointF] = None,
        label: str = "",
    ):
        super().__init__()
        self.start_block = start_block
        self.start_side = start_side
        self.end_block = end_block
        self.end_side = end_side
        self._label = label
        self._nodes: List[QPointF] = []  # промежуточные узлы ломаной (без first/last)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setZValue(-1)  # стрелки под блоками
        # Если при создании передали points — используем как nodes
        if points:
            self._nodes = list(points)
        else:
            # Иначе строим начальный маршрут через _orthogonal_route
            self._init_default_nodes()
        self._rebuild()

    def _init_default_nodes(self):
        """Построить начальный маршрут (nodes) через _orthogonal_route."""
        start_edge = self.start_block.connector_pos(self.start_side)
        end_edge = self.end_block.connector_pos(self.end_side)
        route = self._orthogonal_route(start_edge, end_edge,
                                        self.start_side, self.end_side)
        # route = [start_edge, a, corner, b, end_edge] (или [start_edge, end_edge])
        # nodes — это всё кроме first и last
        if len(route) > 2:
            self._nodes = route[1:-1]
        else:
            self._nodes = []

    def _rebuild(self):
        """Перестроить путь.

        - Начало линии — в ЦЕНТРЕ стартового блока (z-value стрелок ниже блоков,
          поэтому часть линии внутри блока скрыта — без зазора).
        - КОНЕЦ линии — на ГРАНИЦЕ конечного блока (end_edge), чтобы НАКОНЕЧНИК
          был ВИДЕН прямо у блока. Линия НЕ заходит внутрь конечного блока.
        - Промежуточные узлы (_nodes) СОХРАНЯЮТСЯ при перемещении блоков.
        - Линия без заливки, наконечник — отдельный залитый треугольник.
        """
        from PySide6.QtCore import QLineF
        from PySide6.QtGui import QTransform as QT

        start = self.start_block.center_pos()
        end_edge = self.end_block.connector_pos(self.end_side)
        # Линия: от центра старта (скрыта под блоком) → узлы → end_edge (видимый наконечник)
        pts = [start] + list(self._nodes) + [end_edge]

        line_path = QPainterPath(pts[0])
        for q in pts[1:]:
            line_path.lineTo(q)

        # Наконечник в end_edge, ориентация по последнему сегменту линии
        prev = pts[-2] if len(pts) >= 2 else pts[0]
        last = end_edge
        ln = QLineF(prev, last)
        angle = ln.angle()
        arrow_len = 10
        arrow_half = 6
        t = QT()
        t.translate(last.x(), last.y())
        t.rotate(-angle)
        tip = QPolygonF([
            t.map(QPointF(0, 0)),
            t.map(QPointF(-arrow_len, -arrow_half)),
            t.map(QPointF(-arrow_len,  arrow_half)),
        ])

        self._line_path = line_path
        self._tip_polygon = tip
        self._route_pts = pts
        full = QPainterPath(line_path)
        full.addPolygon(tip)
        self.setPath(full)

    def update_ends(self):
        """После перемещения блоков — подправить ближайшие узлы для сохранения
        ортогональности. Если появились диагонали в средних сегментах —
        пересчитать весь маршрут (потеряв пользовательские правки).

        Без этого при перемещении блоков сегменты становятся диагональными
        (центр блока сместился, а узлы остались на старых местах).
        """
        if not self._nodes:
            self._rebuild()
            return
        start = self.start_block.center_pos()
        end = self.end_block.center_pos()
        end_edge = self.end_block.connector_pos(self.end_side)
        # Подправить nodes[0]
        if self.start_side in (TOP_CONNECTOR, BOTTOM_CONNECTOR):
            self._nodes[0] = QPointF(start.x(), self._nodes[0].y())
        else:
            self._nodes[0] = QPointF(self._nodes[0].x(), start.y())
        # Подправить nodes[-1]
        if self.end_side in (TOP_CONNECTOR, BOTTOM_CONNECTOR):
            self._nodes[-1] = QPointF(end.x(), self._nodes[-1].y())
        else:
            self._nodes[-1] = QPointF(self._nodes[-1].x(), end.y())
        # Упростить (убрать дубликаты и коллинеарные)
        full_route = [start] + list(self._nodes) + [end_edge]
        full_route = self._simplify_route(full_route)
        self._nodes = full_route[1:-1]
        # Проверить ортогональность всех сегментов
        has_diagonal = False
        for i in range(len(full_route) - 1):
            p1, p2 = full_route[i], full_route[i+1]
            if abs(p1.x() - p2.x()) > 1 and abs(p1.y() - p2.y()) > 1:
                has_diagonal = True
                break
        if has_diagonal:
            # Пересчитать весь маршрут — иначе будут диагонали
            self._init_default_nodes()
        self._rebuild()

    def route(self) -> List[QPointF]:
        """Полный маршрут: [start_center] + nodes + [end_edge]."""
        start = self.start_block.center_pos()
        end_edge = self.end_block.connector_pos(self.end_side)
        return [start] + list(self._nodes) + [end_edge]

    def segment_at(self, scene_pos: QPointF, hit_radius: float = 12.0):
        """Вернуть индекс сегмента, около середины которого находится scene_pos.
        Сегмент i — между route[i] и route[i+1]. Только для вертикальных/горизонтальных.
        """
        pts = self.route()
        for i in range(len(pts) - 1):
            p1 = pts[i]
            p2 = pts[i + 1]
            # Только ортогональные сегменты
            if abs(p1.x() - p2.x()) > 1 and abs(p1.y() - p2.y()) > 1:
                continue
            mid = QPointF((p1.x() + p2.x()) / 2, (p1.y() + p2.y()) / 2)
            dx = scene_pos.x() - mid.x()
            dy = scene_pos.y() - mid.y()
            # Также проверим расстояние до самого сегмента (вдоль линии)
            on_seg = self._dist_to_segment(scene_pos, p1, p2)
            if dx * dx + dy * dy <= hit_radius * hit_radius or on_seg <= hit_radius:
                return i
        return None

    @staticmethod
    def _dist_to_segment(p: QPointF, a: QPointF, b: QPointF) -> float:
        """Расстояние от точки p до отрезка a-b."""
        from PySide6.QtCore import QLineF
        line = QLineF(a, b)
        # Проекция p на линию
        ax, ay = a.x(), a.y()
        bx, by = b.x(), b.y()
        dx, dy = bx - ax, by - ay
        if dx == 0 and dy == 0:
            return ((p.x() - ax) ** 2 + (p.y() - ay) ** 2) ** 0.5
        t = ((p.x() - ax) * dx + (p.y() - ay) * dy) / (dx * dx + dy * dy)
        t = max(0.0, min(1.0, t))
        proj_x = ax + t * dx
        proj_y = ay + t * dy
        return ((p.x() - proj_x) ** 2 + (p.y() - proj_y) ** 2) ** 0.5

    def drag_segment(self, seg_idx: int, scene_pos: QPointF):
        """Сдвинуть сегмент seg_idx так, чтобы его перпендикулярная координата
        стала равна координате мыши. При необходимости добавляет узлы.

        Логика (как на сайте):
        - Для крайнего сегмента (start↔nodes[0] или nodes[-1]↔end_edge): добавляем
          новый узел, чтобы не двигать сам блок.
        - Для внутренних сегментов: двигаем обе концевые точки сегмента.
        - После drag упрощаем маршрут — коллинеарные точки удаляются,
          нулевые сегменты исчезают. Так «две грани, разделённые двумя углами»
          при выравнивании могут объединиться в одну (ручек станет меньше).
        """
        start = self.start_block.center_pos()
        end_edge = self.end_block.connector_pos(self.end_side)
        route = [start] + list(self._nodes) + [end_edge]

        if seg_idx < 0 or seg_idx >= len(route) - 1:
            return

        p1 = route[seg_idx]
        p2 = route[seg_idx + 1]
        is_vertical = abs(p1.x() - p2.x()) < 1
        is_horizontal = abs(p1.y() - p2.y()) < 1
        if not (is_vertical or is_horizontal):
            return

        if is_vertical:
            new_c = snap(scene_pos.x())
        else:
            new_c = snap(scene_pos.y())

        p1_is_endpoint = (seg_idx == 0)
        p2_is_endpoint = (seg_idx == len(route) - 2)

        # Построить новый маршрут
        new_route = list(route)

        if p1_is_endpoint and p2_is_endpoint:
            # Сегмент между start и end_edge напрямую — вставляем 2 узла
            if is_vertical:
                new_route = [start,
                              QPointF(new_c, start.y()),
                              QPointF(new_c, end_edge.y()),
                              end_edge]
            else:
                new_route = [start,
                              QPointF(start.x(), new_c),
                              QPointF(end_edge.x(), new_c),
                              end_edge]
        elif p1_is_endpoint:
            # p1 = start (фиксирован), p2 = nodes[0]
            if is_vertical:
                inserted = QPointF(new_c, start.y())
                new_p2 = QPointF(new_c, p2.y())
            else:
                inserted = QPointF(start.x(), new_c)
                new_p2 = QPointF(p2.x(), new_c)
            new_route = [start, inserted, new_p2] + route[seg_idx + 2:]
        elif p2_is_endpoint:
            # p1 = nodes[-1], p2 = end_edge (фиксирован)
            if is_vertical:
                inserted = QPointF(new_c, end_edge.y())
                new_p1 = QPointF(new_c, p1.y())
            else:
                inserted = QPointF(end_edge.x(), new_c)
                new_p1 = QPointF(p1.x(), new_c)
            new_route = route[:seg_idx] + [new_p1, inserted, end_edge]
        else:
            # Оба — узлы
            if is_vertical:
                new_p1 = QPointF(new_c, p1.y())
                new_p2 = QPointF(new_c, p2.y())
            else:
                new_p1 = QPointF(p1.x(), new_c)
                new_p2 = QPointF(p2.x(), new_c)
            new_route = route[:seg_idx] + [new_p1, new_p2] + route[seg_idx + 2:]

        # Упростить маршрут (удалить коллинеарные и нулевые сегменты)
        new_route = self._simplify_route(new_route)
        # Сохранить nodes (без first и last)
        self._nodes = new_route[1:-1]
        self._rebuild()

    @staticmethod
    def _simplify_route(route: List[QPointF]) -> List[QPointF]:
        """Удалить коллинеарные точки (3 на одной прямой → среднюю удалить)
        и нулевые сегменты (две одинаковые точки → одну удалить).

        Это реализует логику сайта: когда при drag две грани выравниваются,
        они объединяются в одну — ручек становится меньше.
        """
        if len(route) < 3:
            return route
        # Первый проход: убрать нулевые сегменты (дублирующиеся точки)
        deduped = [route[0]]
        for p in route[1:]:
            last = deduped[-1]
            if abs(p.x() - last.x()) > 0.5 or abs(p.y() - last.y()) > 0.5:
                deduped.append(p)
        if len(deduped) < 3:
            return deduped
        # Второй проход: убрать коллинеарные точки
        result = [deduped[0]]
        for i in range(1, len(deduped) - 1):
            prev = result[-1]
            curr = deduped[i]
            nxt = deduped[i + 1]
            # Три точки на одной вертикальной прямой
            if abs(prev.x() - curr.x()) < 1 and abs(curr.x() - nxt.x()) < 1:
                continue
            # Три точки на одной горизонтальной прямой
            if abs(prev.y() - curr.y()) < 1 and abs(curr.y() - nxt.y()) < 1:
                continue
            result.append(curr)
        result.append(deduped[-1])
        return result

    def _orthogonal_route(self, start: QPointF, end: QPointF,
                           start_side: int, end_side: int) -> List[QPointF]:
        """Ортогональная ломаная между start и end без диагоналей.

        Простая L-образная (один поворот) для большинства случаев.
        Для совпадающих по оси блоков — прямая линия.
        """
        GAP = GRID_SIZE  # отступ от границы
        s_dx, s_dy = CONNECTOR_VEC[start_side]
        e_dx, e_dy = CONNECTOR_VEC[end_side]

        a = QPointF(start.x() + s_dx * GAP, start.y() + s_dy * GAP)
        b = QPointF(end.x() + e_dx * GAP, end.y() + e_dy * GAP)

        # Частный случай 1: блоки на одной вертикали, выход вертикальный, вход вертикальный
        if abs(a.x() - b.x()) < 1 and start_side in (TOP_CONNECTOR, BOTTOM_CONNECTOR) \
           and end_side in (TOP_CONNECTOR, BOTTOM_CONNECTOR):
            return [start, end]

        # Частный случай 2: блоки на одной горизонтали, выход горизонтальный, вход горизонтальный
        if abs(a.y() - b.y()) < 1 and start_side in (LEFT_CONNECTOR, RIGHT_CONNECTOR) \
           and end_side in (LEFT_CONNECTOR, RIGHT_CONNECTOR):
            return [start, end]

        # Общий случай: L-образная ломаная
        # Если выход вертикальный — первая секция вертикальная (от a до b.y), потом горизонтально к b
        # Если выход горизонтальный — первая секция горизонтальная (от a до b.x), потом вертикально к b
        pts = [start, a]
        if start_side in (TOP_CONNECTOR, BOTTOM_CONNECTOR):
            # вертикальная первая секция
            corner = QPointF(a.x(), b.y())
            pts.append(corner)
        else:
            # горизонтальная первая секция
            corner = QPointF(b.x(), a.y())
            pts.append(corner)
        pts.append(b)
        pts.append(end)
        return pts

    def paint(self, painter: QPainter, option, widget=None):
        th = theme()
        col = th.arrow_active if self.isSelected() else th.arrow_color
        pen = QPen(col, ARROW_WIDTH + (1 if self.isSelected() else 0))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setRenderHint(QPainter.Antialiasing, True)

        # Линия — без заливки (открытый путь)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(pen)
        if hasattr(self, "_line_path"):
            painter.drawPath(self._line_path)

        # Наконечник — залитый треугольник
        if hasattr(self, "_tip_polygon"):
            painter.setBrush(QBrush(col))
            painter.setPen(QPen(col, 1))
            painter.drawPolygon(self._tip_polygon)

        # Интерактивные ручки на серединах сегментов — только если стрелка выделена
        if self.isSelected():
            pts = self._route_pts if hasattr(self, "_route_pts") else self.route()
            handle_pen = QPen(QColor("#2196f3"), 1)
            handle_brush = QBrush(QColor("#ffffff"))
            for i in range(len(pts) - 1):
                p1 = pts[i]
                p2 = pts[i + 1]
                # Только для ортогональных сегментов
                if abs(p1.x() - p2.x()) > 1 and abs(p1.y() - p2.y()) > 1:
                    continue
                mid = QPointF((p1.x() + p2.x()) / 2, (p1.y() + p2.y()) / 2)
                # Маленький квадратик 6×6
                r = 4
                painter.setBrush(handle_brush)
                painter.setPen(handle_pen)
                painter.drawRect(QRectF(mid.x() - r, mid.y() - r, 2 * r, 2 * r))

        # Подпись 'да'/'нет'
        if self._label:
            painter.setPen(QPen(th.text_color))
            font = th.block_font(11)
            painter.setFont(font)
            mid = self._label_pos()
            painter.drawText(mid, self._label)

    def _label_pos(self) -> QPointF:
        """Позиция подписи — у первой точки (около начала)."""
        p0 = self.start_block.connector_pos(self.start_side)
        return QPointF(p0.x() + 8, p0.y() - 8)

    def nodes(self) -> List[QPointF]:
        """Вернуть копию списка промежуточных узлов (для save в JSON)."""
        return list(self._nodes)

    def set_nodes(self, nodes: List[QPointF]):
        """Заменить узлы (для load из JSON)."""
        self._nodes = list(nodes)
        self._rebuild()

    def set_label(self, label: str):
        self._label = label
        self.update()

    def label(self) -> str:
        return self._label
