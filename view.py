"""DiagramView — зум, pan, drag-соединение, drag-ресайз блоков.

Особенности:
- Зум колёсиком к курсору (как в браузере)
- Pan средней кнопкой или Alt+drag
- Drag с порта (точки на стороне блока, видна при hover) к другому порту —
  создаёт стрелку
- Drag за ручку ресайза (угол/сторона выделенного блока) — меняет размер блока
- Hover на портах — подсветка
- Сигнал scale_changed(float) — для обновления индикатора масштаба
"""

from __future__ import annotations

from typing import Optional, Tuple

from PySide6.QtCore import Qt, QPointF, QRectF, Signal, QLineF
from PySide6.QtGui import (
    QPainter, QWheelEvent, QMouseEvent, QPen, QColor, QBrush,
    QCursor, QDoubleValidator,
)
from PySide6.QtWidgets import (
    QGraphicsView, QGraphicsLineItem, QLineEdit, QGraphicsProxyWidget,
    QInputDialog,
)

from theme import GRID_SIZE, theme
from items import BlockItem, ArrowItem


class DiagramView(QGraphicsView):
    scale_changed = Signal(float)
    cursor_moved = Signal(QPointF)        # координаты курсора в scene
    block_double_clicked = Signal(object) # BlockItem — для редактирования текста
    blocks_moved = Signal(object, QPointF)  # (list[BlockItem], delta) — для undo

    def __init__(self, scene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHint(QPainter.Antialiasing, True)
        self.setRenderHint(QPainter.SmoothPixmapTransform, True)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setMouseTracking(True)
        self.setViewportUpdateMode(QGraphicsView.SmartViewportUpdate)
        self._min_scale = 0.25
        self._max_scale = 5.0
        self._current_scale = 1.0
        self.scale(self._current_scale, self._current_scale)
        self._panning = False
        self._pan_start: QPointF = None

        # Drag-соединение
        self._pending_conn: Optional[Tuple[BlockItem, int]] = None
        self._pending_line: Optional[QGraphicsLineItem] = None

        # Drag-ресайз
        self._resize_block: Optional[BlockItem] = None
        self._resize_handle: Optional[str] = None

        # Inline-редактор текста блока
        self._text_editor: Optional[QLineEdit] = None
        self._text_proxy: Optional[QGraphicsProxyWidget] = None
        self._editing_block: Optional[BlockItem] = None

        # Drag сегмента стрелки
        self._drag_arrow: Optional[ArrowItem] = None
        self._drag_seg: Optional[int] = None

        # Для undo перемещения: запоминаем центры выделенных блоков перед drag
        self._drag_start_centers: Optional[list] = None  # list of (block, start_center)

    # --- колесо мыши: зум с Ctrl, иначе pan (Shift = горизонталь) -----
    def wheelEvent(self, event: QWheelEvent):
        mods = event.modifiers()
        delta = event.angleDelta().y()

        if mods & Qt.ControlModifier:
            # Зум — только с Ctrl
            zoom_factor = 1.0015 ** delta
            new_scale = self._current_scale * zoom_factor
            if self._min_scale <= new_scale <= self._max_scale:
                self._current_scale = new_scale
                self.scale(zoom_factor, zoom_factor)
            else:
                if new_scale < self._min_scale:
                    f = self._min_scale / self._current_scale
                    self.scale(f, f)
                    self._current_scale = self._min_scale
                elif new_scale > self._max_scale:
                    f = self._max_scale / self._current_scale
                    self.scale(f, f)
                    self._current_scale = self._max_scale
            self.scale_changed.emit(self._current_scale)
            event.accept()
            return

        # Pan колесом — вертикально, Shift — горизонтально
        # Делим delta на 8 для плавного шага (иначе прыгает по 120px)
        step = delta // 8
        if step == 0:
            step = 1 if delta > 0 else -1
        if mods & Qt.ShiftModifier:
            self.horizontalScrollBar().setValue(
                int(self.horizontalScrollBar().value() - step))
        else:
            self.verticalScrollBar().setValue(
                int(self.verticalScrollBar().value() - step))
        event.accept()

    # --- события мыши -------------------------------------------------
    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MiddleButton or \
           (event.button() == Qt.LeftButton and event.modifiers() & Qt.AltModifier):
            self._panning = True
            self._pan_start = event.position()
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return

        if event.button() == Qt.LeftButton:
            scene_pos = self.mapToScene(event.position().toPoint())

            # 0) Сначала проверяем ручки сегментов выделенных стрелок
            found = self.scene().find_arrow_segment_at(scene_pos)
            if found is not None:
                arrow, seg_idx = found
                self._drag_arrow = arrow
                self._drag_seg = seg_idx
                # Снять выделение со всего кроме этой стрелки
                self.scene().clearSelection()
                arrow.setSelected(True)
                self.setCursor(Qt.SizeAllCursor)
                event.accept()
                return

            # 1) Сначала проверяем ручки ресайза на выделенных блоках
            for b in self.scene().blocks():
                if b.isSelected():
                    h = b.handle_at(scene_pos)
                    if h:
                        self._resize_block = b
                        self._resize_handle = h
                        b.begin_resize(h)
                        self.setCursor(self._cursor_for_handle(h))
                        event.accept()
                        return

            # 2) Потом проверяем порты
            port = self.scene().find_port_at(scene_pos)
            if port is not None:
                block, side = port
                self._pending_conn = (block, side)
                self.scene().clearSelection()
                start_pt = block.connector_pos(side)
                line = QGraphicsLineItem(QLineF(start_pt, start_pt))
                pen = QPen(QColor("#2196f3"), 2)
                pen.setDashPattern([6, 4])
                line.setPen(pen)
                line.setZValue(1000)
                self.scene().addItem(line)
                self._pending_line = line
                self.setCursor(Qt.CrossCursor)
                event.accept()
                return

        super().mousePressEvent(event)

        # Запомнить центры выделенных блоков перед drag (для undo)
        if self._drag_arrow is None and self._resize_block is None \
           and self._pending_conn is None and not self._panning:
            sel_blocks = [b for b in self.scene().blocks() if b.isSelected()]
            if sel_blocks:
                self._drag_start_centers = [(b, QPointF(b.center_x, b.center_y)) for b in sel_blocks]
            else:
                self._drag_start_centers = None

    def mouseMoveEvent(self, event: QMouseEvent):
        scene_pos = self.mapToScene(event.position().toPoint())
        # Сигнал с координатами курсора — для статус-бара
        self.cursor_moved.emit(scene_pos)

        # Drag сегмента стрелки
        if self._drag_arrow is not None:
            self._drag_arrow.drag_segment(self._drag_seg, scene_pos)
            event.accept()
            return

        # Drag-ресайз — приоритет, не передаём в базовый класс
        if self._resize_block is not None:
            self._resize_block.resize_with_handle(self._resize_handle, scene_pos)
            event.accept()
            return

        # Drag-соединение — рисуем пунктир + подсвечиваем порты под курсором
        if self._pending_conn is not None:
            start_block, start_side = self._pending_conn
            start_pt = start_block.connector_pos(start_side)
            self._pending_line.setLine(QLineF(start_pt, scene_pos))
            self.scene().set_port_hover_at(scene_pos)
            event.accept()
            return

        # Pan
        if self._panning:
            dp = event.position() - self._pan_start
            self._pan_start = event.position()
            self.horizontalScrollBar().setValue(
                int(self.horizontalScrollBar().value() - dp.x()))
            self.verticalScrollBar().setValue(
                int(self.verticalScrollBar().value() - dp.y()))
            event.accept()
            return

        # Обычное движение мыши — hover на портах и блоках
        try:
            self.scene().set_port_hover_at(scene_pos)
            self._update_block_hover(scene_pos)
            self._update_handle_cursor(scene_pos)
        except Exception:
            pass

        super().mouseMoveEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent):
        """Двойной клик по блоку — начать inline-редактирование текста."""
        if event.button() == Qt.LeftButton:
            scene_pos = self.mapToScene(event.position().toPoint())
            item = self.scene().itemAt(scene_pos, self.transform())
            if isinstance(item, BlockItem):
                self._start_text_edit(item)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def _start_text_edit(self, block: BlockItem):
        """Открыть QLineEdit поверх блока для редактирования текста."""
        # Закрыть предыдущий редактор если был
        self._end_text_edit()
        self._editing_block = block
        edit = QLineEdit()
        edit.setText(block.text)
        edit.setFrame(False)
        edit.setAlignment(Qt.AlignCenter)
        from PySide6.QtGui import QFont
        edit.setFont(QFont("Helvetica", block.font_size))
        edit.setStyleSheet("QLineEdit { background: #ffffff; color: #000000; border: 1px solid #2196f3; padding: 2px; }")
        edit.selectAll()
        # Подписываемся ТОЛЬКО на editingFinished — он срабатывает и при Enter,
        # и при клике вне поля, и при потере фокуса. Избегаем двойного вызова
        # через флаг _editing_in_progress.
        self._editing_in_progress = True
        edit.editingFinished.connect(self._end_text_edit)
        proxy = self.scene().addWidget(edit)
        proxy.setZValue(100)
        # Геометрия: левый-верх блока + его размер
        rect = block.boundingRect().translated(block.pos())
        pad = 6
        geo = QRectF(rect.x() + pad, rect.y() + (rect.height() - 24) / 2,
                      rect.width() - 2 * pad, 24)
        proxy.setGeometry(geo)
        self._text_editor = edit
        self._text_proxy = proxy
        edit.setFocus()

    def _end_text_edit(self):
        """Сохранить текст и закрыть редактор. Защита от повторного входа."""
        if not getattr(self, "_editing_in_progress", False):
            return
        self._editing_in_progress = False
        if self._editing_block is None:
            return
        try:
            if self._text_editor is not None:
                text = self._text_editor.text()
                self._editing_block.set_text(text)
                # Снять фокус ПЕРЕД удалением, чтобы Qt не падал
                self._text_editor.clearFocus()
            if self._text_proxy is not None:
                # deleteLater безопаснее чем removeItem во время сигнала
                self._text_proxy.deleteLater()
        except Exception:
            pass
        self._text_editor = None
        self._text_proxy = None
        self._editing_block = None

    def mouseReleaseEvent(self, event: QMouseEvent):
        if self._drag_arrow is not None and event.button() == Qt.LeftButton:
            self._drag_arrow = None
            self._drag_seg = None
            self.setCursor(Qt.ArrowCursor)
            event.accept()
            return

        if self._panning and (event.button() == Qt.MiddleButton or event.button() == Qt.LeftButton):
            self._panning = False
            self.setCursor(Qt.ArrowCursor)
            event.accept()
            return

        if self._resize_block is not None and event.button() == Qt.LeftButton:
            self._resize_block.end_resize()
            self._resize_block = None
            self._resize_handle = None
            self.setCursor(Qt.ArrowCursor)
            event.accept()
            return

        if self._pending_conn is not None and event.button() == Qt.LeftButton:
            scene_pos = self.mapToScene(event.position().toPoint())
            end_port = self.scene().find_port_at(scene_pos)
            sb, ss = self._pending_conn
            if self._pending_line is not None:
                self.scene().removeItem(self._pending_line)
                self._pending_line = None
            if end_port is not None:
                eb, es = end_port
                if eb is not sb:
                    arrow = ArrowItem(sb, ss, eb, es, label="")
                    self.scene().add_arrow_item(arrow)
                    if sb.block_type == "Условие":
                        self._ask_label_for_arrow(arrow)
            self.scene().clear_port_hover()
            for b in self.scene().blocks():
                b.set_show_ports(False)
            self._pending_conn = None
            self.setCursor(Qt.ArrowCursor)
            event.accept()
            return

        super().mouseReleaseEvent(event)

        # Завершение drag блоков — emit сигнал для undo
        if self._drag_start_centers is not None and event.button() == Qt.LeftButton:
            moved_blocks = []
            deltas = []
            for b, start_center in self._drag_start_centers:
                new_center = QPointF(b.center_x, b.center_y)
                dx = new_center.x() - start_center.x()
                dy = new_center.y() - start_center.y()
                if abs(dx) > 0.5 or abs(dy) > 0.5:
                    moved_blocks.append(b)
                    deltas.append(QPointF(dx, dy))
            if moved_blocks:
                # Считаем общую дельту (по первому блоку)
                self.blocks_moved.emit(moved_blocks, deltas[0])
            self._drag_start_centers = None

    # --- стрелки клавиатуры двигают выделенные блоки ------------------
    def keyPressEvent(self, event):
        from PySide6.QtGui import QKeyEvent
        key = event.key()
        step = GRID_SIZE  # 20px на одно нажатие
        if key == Qt.Key_Left:
            self._nudge_selected(-step, 0)
            event.accept()
            return
        if key == Qt.Key_Right:
            self._nudge_selected(step, 0)
            event.accept()
            return
        if key == Qt.Key_Up:
            self._nudge_selected(0, -step)
            event.accept()
            return
        if key == Qt.Key_Down:
            self._nudge_selected(0, step)
            event.accept()
            return
        super().keyPressEvent(event)

    def _nudge_selected(self, dx: int, dy: int):
        """Сдвинуть выделенные блоки на (dx, dy). Не скроллить viewport."""
        sel = [b for b in self.scene().blocks() if b.isSelected()]
        if not sel:
            return
        for b in sel:
            b.set_center(b.center_x + dx, b.center_y + dy)
        # Обновить стрелки
        for a in self.scene().arrows():
            if a.start_block in sel or a.end_block in sel:
                a.update_ends()
        # Emit сигнал для undo (с общей дельтой)
        self.blocks_moved.emit(sel, QPointF(dx, dy))

    def _update_block_hover(self, scene_pos: QPointF):
        """Показать порты на блоке под курсором, скрыть на остальных."""
        item = self.scene().itemAt(scene_pos, self.transform())
        target_block = item if isinstance(item, BlockItem) else None
        for b in self.scene().blocks():
            b.set_show_ports(b is target_block)

    def _update_handle_cursor(self, scene_pos: QPointF):
        """Менять курсор при hover на ручках ресайза выделенного блока."""
        for b in self.scene().blocks():
            if b.isSelected():
                h = b.handle_at(scene_pos)
                if h:
                    self.setCursor(self._cursor_for_handle(h))
                    return
        self.setCursor(Qt.ArrowCursor)

    @staticmethod
    def _cursor_for_handle(handle: str) -> QCursor:
        return {
            "tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor,
            "tr": Qt.SizeBDiagCursor, "bl": Qt.SizeBDiagCursor,
            "t": Qt.SizeVerCursor,  "b": Qt.SizeVerCursor,
            "l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor,
        }.get(handle, Qt.ArrowCursor)

    def _ask_label_for_arrow(self, arrow: ArrowItem):
        from PySide6.QtWidgets import QInputDialog
        items = ["да", "нет", "(без подписи)"]
        parent = self.window()
        choice, ok = QInputDialog.getItem(
            parent, "Подпись стрелки",
            "Стрелка из условия. Выберите подпись:",
            items, 0, False,
        )
        if ok:
            arrow.set_label("" if choice == "(без подписи)" else choice)

    # --- программный зум ---------------------------------------------
    def zoom_in(self):
        f = 1.2
        new = self._current_scale * f
        if new <= self._max_scale:
            self._current_scale = new
            self.scale(f, f)
            self.scale_changed.emit(self._current_scale)

    def zoom_out(self):
        f = 1 / 1.2
        new = self._current_scale * f
        if new >= self._min_scale:
            self._current_scale = new
            self.scale(f, f)
            self.scale_changed.emit(self._current_scale)

    def zoom_reset(self):
        f = 1.0 / self._current_scale
        self.scale(f, f)
        self._current_scale = 1.0
        self.scale_changed.emit(self._current_scale)

    def current_scale(self) -> float:
        return self._current_scale

    def jump_to(self, scene_pt: QPointF):
        self.centerOn(scene_pt)

    def jump_to_rect(self, rect: QRectF):
        self.ensureVisible(rect, 50, 50)

    def resizeEvent(self, event):
        super().resizeEvent(event)

    def viewport_center_scene(self) -> QPointF:
        return self.mapToScene(self.viewport().rect().center())
