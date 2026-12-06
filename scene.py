"""DiagramScene — модель всей блок-схемы.

Хранит блоки и стрелки. Отвечает за:
- сетку фона (drawBackground)
- snap к сетке при перемещении (через BlockItem.itemChange)
- загрузку/сохранение в JSON (родной формат оригинала)
- размещение нового фрагмента: 'рядом с существующим' или 'в центре view' если пусто
- выделение только что сгенерированных блоков + мгновенный скролл к ним
"""

from __future__ import annotations

import json
from typing import List, Tuple, Optional

from PySide6.QtCore import QRectF, QPointF, Qt, QSize
from PySide6.QtGui import (
    QPainter, QPen, QColor, QBrush, QLinearGradient, QFont,
)
from PySide6.QtWidgets import QGraphicsScene

from theme import GRID_SIZE, theme
from items import BlockItem, ArrowItem, snap
from parsers import parse_diagram_text


class DiagramScene(QGraphicsScene):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setItemIndexMethod(QGraphicsScene.NoIndex)  # стабильнее при больших схемах
        self.setSceneRect(-10000, -10000, 20000, 20000)  # «бесконечный» холст
        self._blocks: List[BlockItem] = []
        self._arrows: List[ArrowItem] = []
        self._show_grid = True  # показывать сетку фона

    # --- список элементов ----------------------------------------------
    def blocks(self) -> List[BlockItem]:
        return self._blocks

    def arrows(self) -> List[ArrowItem]:
        return self._arrows

    # --- сетка ---------------------------------------------------------
    def show_grid(self) -> bool:
        return self._show_grid

    def set_show_grid(self, show: bool):
        self._show_grid = show
        self.update()

    def drawBackground(self, painter: QPainter, rect: QRectF):
        th = theme()
        painter.fillRect(rect, th.background)

        if not self._show_grid:
            return

        # Мелкая сетка каждые GRID_SIZE, крупная — каждые GRID_SIZE*5
        left = int(rect.left()) - (int(rect.left()) % GRID_SIZE)
        top = int(rect.top()) - (int(rect.top()) % GRID_SIZE)

        pen_minor = QPen(th.grid_minor, 1)
        pen_major = QPen(th.grid_major, 1)

        x = left
        while x < rect.right():
            painter.setPen(pen_major if x % (GRID_SIZE * 5) == 0 else pen_minor)
            painter.drawLine(x, int(rect.top()), x, int(rect.bottom()))
            x += GRID_SIZE
        y = top
        while y < rect.bottom():
            painter.setPen(pen_major if y % (GRID_SIZE * 5) == 0 else pen_minor)
            painter.drawLine(int(rect.left()), y, int(rect.right()), y)
            y += GRID_SIZE

    # --- добавление / удаление ----------------------------------------
    def add_block_item(self, block: BlockItem):
        self.addItem(block)
        self._blocks.append(block)

    def add_arrow_item(self, arrow: ArrowItem):
        self.addItem(arrow)
        self._arrows.append(arrow)
        arrow.setZValue(-1)

    def remove_block(self, block: BlockItem):
        # Сначала удаляем все стрелки, подключённые к этому блоку
        attached = [a for a in self._arrows if a.start_block is block or a.end_block is block]
        for a in attached:
            self.removeItem(a)
            self._arrows.remove(a)
        self.removeItem(block)
        self._blocks.remove(block)

    def clear_all(self):
        for a in list(self._arrows):
            self.removeItem(a)
        for b in list(self._blocks):
            self.removeItem(b)
        self._blocks.clear()
        self._arrows.clear()

    # --- нормализация размеров (кнопка пользователя) ------------------
    def normalize_sizes(self):
        """Привести все блоки к 120x40, ввод/вывод и дисплей — 100x40."""
        from theme import NORMALIZE_SIZES
        for b in self._blocks:
            w, h = NORMALIZE_SIZES.get(b.block_type, (120, 40))
            b.set_size(w, h)
        # Обновить стрелки
        for a in self._arrows:
            a.update_ends()

    # --- сериализация --------------------------------------------------
    def to_json(self) -> str:
        """Родной формат оригинала: {blocks:[...], arrows:[...], x0, y0}."""
        blocks_json = [b.to_dict() for b in self._blocks]
        # Индексируем блоки по id объекта для ссылок
        block_index = {id(b): i for i, b in enumerate(self._blocks)}
        arrows_json = []
        for a in self._arrows:
            si = block_index.get(id(a.start_block), -1)
            ei = block_index.get(id(a.end_block), -1)
            nodes = a.nodes() if hasattr(a, "nodes") else []
            arrows_json.append({
                "startIndex": si,
                "endIndex": ei,
                "startConnectorIndex": a.start_side,
                "endConnectorIndex": a.end_side,
                "nodes": [{"x": int(p.x()), "y": int(p.y())} for p in nodes],
                "counts": [1] * (len(nodes) + 2),
                "label": a._label,
            })
        diagram = {
            "blocks": blocks_json,
            "arrows": arrows_json,
            "x0": 0, "y0": 0,
        }
        return json.dumps(diagram, ensure_ascii=False, indent=2)

    # --- загрузка фрагмента из текста (JSON или Mermaid) --------------
    def load_fragment_from_text(self, text: str) -> Tuple[List[BlockItem], List[ArrowItem]]:
        """Парсит текст (JSON или Mermaid) и добавляет как новый фрагмент.

        Возвращает списки добавленных блоков/стрелок.
        Размещение:
          - если сцена пуста → в центре текущего view (использует placement_origin)
          - иначе → справа от самого правого блока, с зазором 40px
        Новые блоки выделяются, всё остальное снимается.
        """
        blocks_data, arrows_data = parse_diagram_text(text)
        if not blocks_data:
            raise ValueError("Не удалось разобрать текст как JSON или Mermaid — нет ни одного блока.")

        # Определяем сдвиг
        dx, dy = self._compute_placement_offset(blocks_data)
        new_blocks: List[BlockItem] = []
        id_map = {}  # внешний id (из JSON/Mermaid) -> BlockItem

        for bd in blocks_data:
            bx = bd.get("x", 0)
            by = bd.get("y", 0)
            bid = bd.get("id", None)
            b = BlockItem.from_dict(bd)
            b.set_center(bx + dx, by + dy)
            self.add_block_item(b)
            new_blocks.append(b)
            if bid is not None:
                id_map[bid] = b

        # По умолчанию связываем через индексы, если есть
        new_arrows: List[ArrowItem] = []
        for ad in arrows_data:
            try:
                sb = self._resolve_endpoint(ad.get("start"), ad.get("startIndex"),
                                            ad.get("start_id"), new_blocks, id_map)
                eb = self._resolve_endpoint(ad.get("end"), ad.get("endIndex"),
                                            ad.get("end_id"), new_blocks, id_map)
            except KeyError:
                continue
            if sb is None or eb is None:
                continue
            ss = int(ad.get("startConnectorIndex", ad.get("from_side", 2)))
            es = int(ad.get("endConnectorIndex", ad.get("to_side", 0)))
            label = ad.get("label", "")
            nodes_pts = [QPointF(n["x"] + dx, n["y"] + dy) for n in ad.get("nodes", [])]
            arrow = ArrowItem(sb, ss, eb, es, points=nodes_pts, label=label)
            self.add_arrow_item(arrow)
            new_arrows.append(arrow)

        # Снять старое выделение, выделить новое
        self.clearSelection()
        for b in new_blocks:
            b.setSelected(True)
        for a in new_arrows:
            a.setSelected(True)

        return new_blocks, new_arrows

    def _resolve_endpoint(self, external_id, idx, ext_id_alt, new_blocks, id_map):
        """Найти блок-конец стрелки. Приоритет: id_map (если есть 'id'), иначе индекс."""
        bid = external_id if external_id is not None else ext_id_alt
        if bid is not None and bid in id_map:
            return id_map[bid]
        if isinstance(idx, int) and 0 <= idx < len(new_blocks):
            return new_blocks[idx]
        return None

    def _compute_placement_offset(self, blocks_data: List[dict]) -> Tuple[int, int]:
        """Сдвиг для нового фрагмента.

        Логика (требование пользователя):
        - если на сцене уже есть блоки → ставим ПРАВЕЕ самого правого, зазор 40
        - если пусто → используем placement_origin (центр текущего view)
        """
        if not self._blocks:
            origin = getattr(self, "_placement_origin", None)
            if origin is None:
                origin = QPointF(0, 0)
            # Центр фрагмента (по bbox входных данных) должен попасть в origin
            xs = [b.get("x", 0) for b in blocks_data]
            ys = [b.get("y", 0) for b in blocks_data]
            cx = (min(xs) + max(xs)) / 2 if xs else 0
            cy = (min(ys) + max(ys)) / 2 if ys else 0
            return int(origin.x() - cx), int(origin.y() - cy)

        # Существующие блоки — найти right_max
        right_max = max(b.right() for b in self._blocks)
        top_min = min(b.top() for b in self._blocks)
        # Новый фрагмент: найти его left_min
        xs = [b.get("x", 0) for b in blocks_data]
        ys = [b.get("y", 0) for b in blocks_data]
        if not xs:
            return 0, 0
        left_min = min(xs) - 60  # ~половина ширины блока
        top_min_in = min(ys)
        gap = 40  # требование: «не вплотную»
        return int(right_max + gap - left_min), int(top_min - top_min_in)

    def set_placement_origin(self, scene_pt: QPointF):
        """Запомнить точку, куда ставить фрагмент, если сцена пуста."""
        self._placement_origin = scene_pt

    # --- после перемещения блоков обновить стрелки --------------------
    def update_arrows(self):
        for a in self._arrows:
            a.update_ends()

    # --- поиск порта под курсором (для drag-соединения) ---------------
    def find_port_at(self, scene_pt: QPointF):
        """Вернуть (block, side_index) если scene_pt около порта какого-то блока."""
        # Сначала проверяем верхние по z-order (последние в списке)
        for b in reversed(self._blocks):
            side = b.port_at(scene_pt)
            if side is not None:
                return b, side
        return None

    # --- сбросить hover со всех портов --------------------------------
    def clear_port_hover(self):
        for b in self._blocks:
            b.set_hover_port(None)

    def set_port_hover_at(self, scene_pt: QPointF):
        """Подсветить порт под курсором + показать порты на этом блоке."""
        found = self.find_port_at(scene_pt)
        for b in self._blocks:
            b.set_hover_port(None)
        if found:
            b, side = found
            b.set_show_ports(True)
            b.set_hover_port(side)

    # --- поиск сегмента стрелки под курсором (для drag-правки) ----------
    def find_arrow_segment_at(self, scene_pt: QPointF):
        """Вернуть (arrow, seg_idx) если scene_pt около сегмента выделенной (или любой) стрелки.

        ВАЖНО: если под курсором есть блок — НЕ возвращать сегмент.
        Линия стрелки выходит из центра блока (z-value ниже блока), поэтому
        под блоком всегда есть сегмент стрелки. Но пользователь хочет
        взаимодействовать с блоком, не со скрытой линией.
        """
        # Сначала — есть ли блок под курсором?
        item = self.itemAt(scene_pt, self.views()[0].transform() if self.views() else None)
        if isinstance(item, BlockItem):
            return None
        # Сначала проверяем выделенные стрелки
        for a in self._arrows:
            if a.isSelected():
                seg = a.segment_at(scene_pt)
                if seg is not None:
                    return a, seg
        # Потом все остальные
        for a in self._arrows:
            seg = a.segment_at(scene_pt)
            if seg is not None:
                return a, seg
        return None
