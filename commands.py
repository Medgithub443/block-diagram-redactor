"""UNDO/REDO команды.

QUndoStack хранится в DiagramScene. Каждое значимое действие (добавить,
удалить, переместить, изменить размер, нормализовать) — отдельная команда.
"""

from __future__ import annotations

from typing import List

from PySide6.QtGui import QUndoCommand
from PySide6.QtCore import QPointF

from items import BlockItem, ArrowItem


class AddBlocksCommand(QUndoCommand):
    def __init__(self, scene, blocks: List[BlockItem], arrows: List[ArrowItem],
                 select_new: bool = True):
        super().__init__("Добавить фрагмент")
        self._scene = scene
        self._blocks = blocks
        self._arrows = arrows
        self._select_new = select_new
        self._first = True

    def undo(self):
        for a in self._arrows:
            if a.scene() == self._scene:
                self._scene.removeItem(a)
                self._scene.arrows().remove(a)
        for b in self._blocks:
            if b.scene() == self._scene:
                self._scene.removeItem(b)
                self._scene.blocks().remove(b)

    def redo(self):
        for b in self._blocks:
            if b.scene() is None:
                self._scene.add_block_item(b)
        for a in self._arrows:
            if a.scene() is None:
                self._scene.add_arrow_item(a)
        if self._select_new:
            self._scene.clearSelection()
            for b in self._blocks:
                b.setSelected(True)
            for a in self._arrows:
                a.setSelected(True)


class NormalizeSizesCommand(QUndoCommand):
    """Привести размеры всех блоков к стандарту (120x40 / IO 100x40).

    Запоминает старые размеры для отмены.
    """
    def __init__(self, scene):
        super().__init__("Нормализовать размеры")
        self._scene = scene
        self._before = [(b, b.width, b.height) for b in scene.blocks()]
        from theme import NORMALIZE_SIZES
        self._sizes = NORMALIZE_SIZES

    def undo(self):
        for b, w, h in self._before:
            b.set_size(w, h)
        for a in self._scene.arrows():
            a.update_ends()

    def redo(self):
        for b, _w, _h in self._before:
            w, h = self._sizes.get(b.block_type, (120, 40))
            b.set_size(w, h)
        for a in self._scene.arrows():
            a.update_ends()


class DeleteSelectedCommand(QUndoCommand):
    def __init__(self, scene):
        super().__init__("Удалить выделенное")
        self._scene = scene
        self._blocks = [b for b in scene.blocks() if b.isSelected()]
        # Стрелки: либо выделенные сами, либо подключённые к удаляемым блокам
        removed_block_set = set(id(b) for b in self._blocks)
        self._arrows = [
            a for a in scene.arrows()
            if a.isSelected() or id(a.start_block) in removed_block_set
            or id(a.end_block) in removed_block_set
        ]

    def undo(self):
        for b in self._blocks:
            if b.scene() is None:
                self._scene.add_block_item(b)
        for a in self._arrows:
            if a.scene() is None:
                self._scene.add_arrow_item(a)

    def redo(self):
        for a in self._arrows:
            if a.scene() == self._scene:
                self._scene.removeItem(a)
                self._scene.arrows().remove(a)
        for b in self._blocks:
            if b.scene() == self._scene:
                self._scene.removeItem(b)
                self._scene.blocks().remove(b)


class MoveBlocksCommand(QUndoCommand):
    """Перемещение блоков на дельту. Запоминает список блоков и дельту.

    undo — двигает обратно на -delta
    redo — двигает вперёд на +delta
    """
    def __init__(self, scene, moved_blocks: List[BlockItem], delta: QPointF):
        super().__init__("Переместить блоки")
        self._scene = scene
        self._blocks = list(moved_blocks)
        self._delta = QPointF(delta.x(), delta.y())
        # При первом redo() блоки уже сдвинуты на delta — не делаем повторного сдвига
        self._first_redo = True

    def undo(self):
        for b in self._blocks:
            b.set_center(b.center_x - self._delta.x(),
                         b.center_y - self._delta.y())
        for a in self._scene.arrows():
            a.update_ends()

    def redo(self):
        if self._first_redo:
            # Блоки уже на месте — просто обновить стрелки
            self._first_redo = False
            for a in self._scene.arrows():
                a.update_ends()
            return
        for b in self._blocks:
            b.set_center(b.center_x + self._delta.x(),
                         b.center_y + self._delta.y())
        for a in self._scene.arrows():
            a.update_ends()
