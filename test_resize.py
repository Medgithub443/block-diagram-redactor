"""Тест ресайза блоков: имитация drag-сценария без UI.

Проверяем, что:
- При последовательных resize_with_handle вызовах блок не «прыгает»
- Размер меняется плавно от исходного к финальному
- Центр блока не сдвигается при drag за правый нижний угол (фиксируются left/top)
"""
import os, sys
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF
app = QApplication(sys.argv)

from main import MainWindow
from items import BlockItem, snap
from theme import BLOCK_TYPE, GRID_SIZE

print(f"GRID_SIZE = {GRID_SIZE}")

win = MainWindow()
win.scene.clear_all()

# Создаём блок 120x40 в (0,0)
b = BlockItem(x=0, y=0, text="test", width=120, height=40, type=BLOCK_TYPE)
win.scene.add_block_item(b)
b.setSelected(True)

orig_left = b.left()
orig_top = b.top()
orig_right = b.right()
orig_bottom = b.bottom()
print(f"Original: left={orig_left}, top={orig_top}, right={orig_right}, bottom={orig_bottom}, w={b.width}, h={b.height}")

# Начинаем drag-ресайз за правый нижний угол
b.begin_resize("br")

# Имитируем drag: мышь идёт от (60, 20) (исходный br) до (180, 80) с шагом 20px
positions = [(60, 20), (80, 40), (100, 60), (120, 80), (140, 100), (160, 120), (180, 140)]
prev_w = None
prev_h = None
prev_cx = None
prev_cy = None
for i, (px, py) in enumerate(positions):
    b.resize_with_handle("br", QPointF(px, py))
    cx, cy = b.center_x, b.center_y
    if prev_w is not None:
        # Проверки: не должно быть резких скачков
        assert abs(b.width - prev_w) <= 100, f"Step {i}: width jump {b.width} vs {prev_w}"
        assert abs(b.height - prev_h) <= 100, f"Step {i}: height jump"
        assert abs(cx - prev_cx) <= 60, f"Step {i}: cx jump {cx} vs {prev_cx}"
        assert abs(cy - prev_cy) <= 60, f"Step {i}: cy jump"
    prev_w = b.width
    prev_h = b.height
    prev_cx = cx
    prev_cy = cy
    print(f"  Step {i} mouse=({px},{py}): left={b.left()}, top={b.top()}, right={b.right()}, bottom={b.bottom()}, w={b.width}, h={b.height}, center=({cx},{cy})")

# Проверка: при drag за 'br' left и top НЕ должны меняться
assert b.left() == orig_left, f"left changed: {b.left()} != {orig_left}"
assert b.top() == orig_top, f"top changed: {b.top()} != {orig_top}"
print(f"\nOK: left={b.left()} и top={b.top()} остались как были ({orig_left}, {orig_top})")
print(f"Final: width={b.width}, height={b.height}")

b.end_resize()

# Тест 2: drag за левый верхний угол — right/bottom не должны меняться
b2 = BlockItem(x=200, y=200, text="b2", width=120, height=40, type=BLOCK_TYPE)
win.scene.add_block_item(b2)
b2.setSelected(True)
orig_right2 = b2.right()
orig_bottom2 = b2.bottom()
print(f"\nBlock2 original: right={orig_right2}, bottom={orig_bottom2}")

b2.begin_resize("tl")
for px, py in [(140, 180), (120, 160), (100, 140), (80, 120)]:
    b2.resize_with_handle("tl", QPointF(px, py))
    print(f"  mouse=({px},{py}): left={b2.left()}, top={b2.top()}, right={b2.right()}, bottom={b2.bottom()}, w={b2.width}, h={b2.height}")
b2.end_resize()

assert b2.right() == orig_right2, f"right changed: {b2.right()} != {orig_right2}"
assert b2.bottom() == orig_bottom2, f"bottom changed: {b2.bottom()} != {orig_bottom2}"
print(f"\nOK: right={b2.right()} и bottom={b2.bottom()} остались как были")

print("\nALL RESIZE TESTS PASSED — нет скачков и кумулятивной ошибки")
