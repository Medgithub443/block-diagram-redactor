"""Тесты: undo перемещения, arrow keys, мини-редактор условия."""
import os, sys
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QKeyEvent, QUndoStack
app = QApplication(sys.argv)

from main import MainWindow
from items import BlockItem
from theme import BLOCK_TYPE, BEGIN_END_TYPE, GRID_SIZE
from commands import MoveBlocksCommand

win = MainWindow()
win.scene.clear_all()

# Тест 1: undo перемещения
b1 = BlockItem(x=0, y=0, text="A", width=120, height=40, type=BLOCK_TYPE)
win.scene.add_block_item(b1)
orig_x = b1.center_x
orig_y = b1.center_y
print(f"Original: ({orig_x}, {orig_y})")

# Эмулируем перемещение: emit blocks_moved
b1.set_center(100, 100)
win._on_blocks_moved([b1], QPointF(100, 100))
print(f"After move: ({b1.center_x}, {b1.center_y})")
assert b1.center_x == 100

# Undo
win.undo_stack.undo()
print(f"After undo: ({b1.center_x}, {b1.center_y})")
assert b1.center_x == orig_x, f"undo: {b1.center_x} != {orig_x}"
assert b1.center_y == orig_y, f"undo: {b1.center_y} != {orig_y}"

# Redo
win.undo_stack.redo()
print(f"After redo: ({b1.center_x}, {b1.center_y})")
assert b1.center_x == 100
assert b1.center_y == 100
print("OK: undo/redo перемещения работает")

# Тест 2: arrow keys двигают выделенный блок
b1.setSelected(True)
old_x = b1.center_x
# Эмулируем нажатие стрелки Right
from PySide6.QtCore import QEvent
ev = QKeyEvent(QEvent.KeyPress, Qt.Key_Right, Qt.NoModifier)
win.view.keyPressEvent(ev)
new_x = b1.center_x
print(f"\nArrow Right: {old_x} -> {new_x}, delta = {new_x - old_x}")
assert new_x - old_x == GRID_SIZE, f"Arrow Right должен сдвинуть на {GRID_SIZE}, got {new_x - old_x}"
print(f"OK: arrow keys двигают блок на {GRID_SIZE}px")

# Undo arrow key
win.undo_stack.undo()
assert b1.center_x == old_x, f"undo arrow: {b1.center_x} != {old_x}"
print("OK: undo arrow key работает")

# Тест 3: стрелки не должны влиять на viewport
# Сохраняем позицию скролла, нажимаем стрелку, проверяем что не изменилась
h_val_before = win.view.horizontalScrollBar().value()
v_val_before = win.view.verticalScrollBar().value()
ev = QKeyEvent(QEvent.KeyPress, Qt.Key_Up, Qt.NoModifier)
win.view.keyPressEvent(ev)
h_val_after = win.view.horizontalScrollBar().value()
v_val_after = win.view.verticalScrollBar().value()
assert h_val_after == h_val_before, f"h scroll changed: {h_val_before} -> {h_val_after}"
assert v_val_after == v_val_before, f"v scroll changed: {v_val_before} -> {v_val_after}"
print("OK: стрелки не скроллят viewport")

# Тест 4: подписи да/нет на условии
from theme import CONDITION_TYPE, IN_OUT_TYPE
from items import ArrowItem, BOTTOM_CONNECTOR, TOP_CONNECTOR, RIGHT_CONNECTOR, LEFT_CONNECTOR
cond = BlockItem(x=0, y=200, text="X?", width=120, height=40, type=CONDITION_TYPE)
b_yes = BlockItem(x=-200, y=320, text="да-ветвь", width=120, height=40, type=BLOCK_TYPE)
b_no = BlockItem(x=200, y=320, text="нет-ветвь", width=120, height=40, type=BLOCK_TYPE)
win.scene.add_block_item(cond)
win.scene.add_block_item(b_yes)
win.scene.add_block_item(b_no)
arrow_yes = ArrowItem(cond, LEFT_CONNECTOR, b_yes, TOP_CONNECTOR, label="да")
arrow_no = ArrowItem(cond, RIGHT_CONNECTOR, b_no, TOP_CONNECTOR, label="нет")
win.scene.add_arrow_item(arrow_yes)
win.scene.add_arrow_item(arrow_no)

# Проверим, что метки доступы через labels_by_side
labels = {}
for a in win.scene.arrows():
    if a.start_block is cond:
        labels[a.start_side] = a.label()
print(f"\nCondition labels by side: {labels}")
assert labels[LEFT_CONNECTOR] == "да"
assert labels[RIGHT_CONNECTOR] == "нет"
print("OK: условие знает свои подписи по сторонам")

# Тест 5: мини-редактор условия меняет подписи
# Симулируем: поменяем местами да и нет
arrow_yes.set_label("нет")
arrow_no.set_label("да")
labels = {}
for a in win.scene.arrows():
    if a.start_block is cond:
        labels[a.start_side] = a.label()
assert labels[LEFT_CONNECTOR] == "нет"
assert labels[RIGHT_CONNECTOR] == "да"
print("OK: можно менять подписи через API (как делает мини-редактор)")

print("\nALL NEW TESTS PASSED")
