"""Тест логики стрелок: drag сегмента, упрощение маршрута."""
import os, sys
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF
app = QApplication(sys.argv)

from main import MainWindow
from items import BlockItem, ArrowItem, snap
from theme import BLOCK_TYPE, BEGIN_END_TYPE, BOTTOM_CONNECTOR, TOP_CONNECTOR

win = MainWindow()
win.scene.clear_all()

# Создаём 2 блока и стрелку между ними
b1 = BlockItem(x=0, y=0, text="A", width=120, height=40, type=BLOCK_TYPE)
b2 = BlockItem(x=0, y=200, text="B", width=120, height=40, type=BLOCK_TYPE)
win.scene.add_block_item(b1)
win.scene.add_block_item(b2)
arrow = ArrowItem(b1, BOTTOM_CONNECTOR, b2, TOP_CONNECTOR, label="")
win.scene.add_arrow_item(arrow)

print(f"Initial nodes: {[(int(p.x()), int(p.y())) for p in arrow.nodes()]}")
print(f"Initial route: {[(int(p.x()), int(p.y())) for p in arrow.route()]}")

# Тест 1: drag первого сегмента (вертикальный) — должен добавить узел
# Сегмент 0: start → nodes[0] (вертикальный). Двигаем x вправо.
arrow.drag_segment(0, QPointF(100, 50))
print(f"\nAfter drag seg 0 to x=100:")
print(f"  nodes: {[(int(p.x()), int(p.y())) for p in arrow.nodes()]}")
print(f"  route: {[(int(p.x()), int(p.y())) for p in arrow.route()]}")
# Должно добавиться узлов
assert len(arrow.nodes()) > 0, "Должны появиться узлы"

# Тест 2: drag другого сегмента — должен упроститься при выравнивании
# Сначала выберем конкретный сегмент и подвинем так, чтобы создать коллинеарность
n_before = len(arrow.nodes())
print(f"\nBefore drag: {n_before} nodes")

# Получим середины сегментов
route = arrow.route()
for i in range(len(route) - 1):
    p1, p2 = route[i], route[i+1]
    mid = QPointF((p1.x()+p2.x())/2, (p1.y()+p2.y())/2)
    print(f"  seg {i}: ({int(p1.x())},{int(p1.y())}) -> ({int(p2.x())},{int(p2.y())}), mid=({int(mid.x())},{int(mid.y())})")

# Найти горизонтальный сегмент и подвинуть его
for i in range(len(route) - 1):
    p1, p2 = route[i], route[i+1]
    if abs(p1.y() - p2.y()) < 1 and abs(p1.x() - p2.x()) > 10:
        # Горизонтальный — двигаем по y
        # Подвинем к y одного из соседних сегментов, чтобы вызвать упрощение
        # Сначала просто подвинем к y=120
        arrow.drag_segment(i, QPointF(p1.x(), 120))
        print(f"\nAfter drag horizontal seg {i} to y=120:")
        print(f"  nodes: {[(int(p.x()), int(p.y())) for p in arrow.nodes()]}")
        print(f"  route: {[(int(p.x()), int(p.y())) for p in arrow.route()]}")
        break

# Тест 3: имитация "объединения двух граней в одну"
# Создаём Z-образную стрелку с 2 поворотами и пробуем выровнять
b3 = BlockItem(x=400, y=0, text="C", width=120, height=40, type=BLOCK_TYPE)
b4 = BlockItem(x=400, y=400, text="D", width=120, height=40, type=BLOCK_TYPE)
win.scene.add_block_item(b3)
win.scene.add_block_item(b4)
arrow2 = ArrowItem(b3, BOTTOM_CONNECTOR, b4, TOP_CONNECTOR, label="")
win.scene.add_arrow_item(arrow2)

# Сначала двигаем первый сегмент вбок (создаём Z)
arrow2.drag_segment(0, QPointF(500, 20))
print(f"\nArrow2 after drag seg 0 to x=500:")
print(f"  nodes: {[(int(p.x()), int(p.y())) for p in arrow2.nodes()]}")

# Теперь подвинем горизонтальный сегмент так, чтобы он выровнялся с другим
route2 = arrow2.route()
for i in range(len(route2) - 1):
    p1, p2 = route2[i], route2[i+1]
    if abs(p1.y() - p2.y()) < 1 and abs(p1.x() - p2.x()) > 10:
        # Подвинем к y=200 (центр между блоками)
        arrow2.drag_segment(i, QPointF(p1.x(), 200))
        print(f"\nArrow2 after drag horizontal seg {i} to y=200:")
        print(f"  nodes: {[(int(p.x()), int(p.y())) for p in arrow2.nodes()]}")
        print(f"  route: {[(int(p.x()), int(p.y())) for p in arrow2.route()]}")
        break

# Проверка: после drag должно быть упрощение (коллинеарные точки удаляются)
# Просто проверим, что нет 3 точек на одной прямой
def has_collinear(route):
    for i in range(1, len(route) - 1):
        prev, curr, nxt = route[i-1], route[i], route[i+1]
        if abs(prev.x() - curr.x()) < 1 and abs(curr.x() - nxt.x()) < 1:
            return True, i
        if abs(prev.y() - curr.y()) < 1 and abs(curr.y() - nxt.y()) < 1:
            return True, i
    return False, -1

for ar in [arrow, arrow2]:
    has, idx = has_collinear(ar.route())
    assert not has, f"Стрелка имеет коллинеарные точки на индексе {idx}: {[(int(p.x()), int(p.y())) for p in ar.route()]}"

print("\nALL ARROW TESTS PASSED — drag работает, упрощение срабатывает")

# Тест 4: при перемещении блока — крайние узлы подправляются для ортогональности
# (иначе будут диагонали). Средние узлы сохраняются.
arrow2_nodes_before = [QPointF(p.x(), p.y()) for p in arrow2.nodes()]
print(f"\nArrow2 nodes before move: {[(int(p.x()), int(p.y())) for p in arrow2_nodes_before]}")

# Двигаем блок b3
b3.set_center(500, 0)
arrow2.update_ends()
arrow2_nodes_after = arrow2.nodes()
print(f"Arrow2 nodes after move: {[(int(p.x()), int(p.y())) for p in arrow2_nodes_after]}")
# Проверим, что все сегменты ортогональны (нет диагоналей)
route = arrow2.route()
for i in range(len(route) - 1):
    p1, p2 = route[i], route[i+1]
    is_orth = abs(p1.x() - p2.x()) < 1 or abs(p1.y() - p2.y()) < 1
    assert is_orth, f"Сегмент {i} диагональный: ({p1.x():.0f},{p1.y():.0f}) -> ({p2.x():.0f},{p2.y():.0f})"
print("OK: после перемещения блока все сегменты ортогональны (нет диагоналей)")
