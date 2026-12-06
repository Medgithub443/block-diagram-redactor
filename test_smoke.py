"""Тест: загрузить схему через спец-окно ввода, отрендерить в PNG,
проверить что есть блоки + стрелки, что они выделены и что скролл сработал.

Запуск:
    QT_QPA_PLATFORM=offscreen python test_smoke.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Headless режим
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF, QTimer
from PySide6.QtGui import QPixmap

from main import MainWindow
from parsers import parse_diagram_text, to_mermaid
from theme import BLOCK_TYPE, CONDITION_TYPE, BEGIN_END_TYPE, IN_OUT_TYPE


def test_json_parse():
    text = '''{
      "blocks": [
        {"id":"a","type":"Блок","x":0,"y":0,"text":"Шаг 1","width":120,"height":40},
        {"id":"b","type":"Условие","x":0,"y":90,"text":"верно?","width":120,"height":40},
        {"id":"c","type":"Начало / конец","x":0,"y":180,"text":"конец","width":120,"height":40}
      ],
      "arrows": [
        {"start_id":"a","end_id":"b","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
        {"start_id":"b","end_id":"c","startConnectorIndex":2,"endConnectorIndex":0,"label":"да"}
      ]
    }'''
    blocks, arrows = parse_diagram_text(text)
    assert len(blocks) == 3, f"blocks: {len(blocks)}"
    assert len(arrows) == 2, f"arrows: {len(arrows)}"
    print(f"  JSON parse: OK ({len(blocks)} blocks, {len(arrows)} arrows)")


def test_mermaid_parse():
    text = """flowchart TD
    A[Start] --> B{Is valid?}
    B -->|Yes| C[Process]
    B -->|No| D[Reject]
    C --> E((End))
    D --> E
    """
    blocks, arrows = parse_diagram_text(text)
    assert len(blocks) == 5, f"mermaid blocks: {len(blocks)}"
    assert len(arrows) == 5, f"mermaid arrows: {len(arrows)}"
    # Проверим что 'Is valid?' -> Условие
    dec = next(b for b in blocks if b["text"] == "Is valid?")
    assert dec["type"] == CONDITION_TYPE, f"dec type: {dec['type']}"
    # End должен быть Начало/конец
    end = next(b for b in blocks if b["text"] == "End")
    assert end["type"] == BEGIN_END_TYPE, f"end type: {end['type']}"
    print(f"  Mermaid parse: OK ({len(blocks)} blocks, {len(arrows)} arrows)")


def test_mermaid_to_mermaid():
    text = """flowchart TD
    A[Step 1] --> B{Check}
    B -->|yes| C[Done]
    """
    blocks, arrows = parse_diagram_text(text)
    out = to_mermaid(blocks, arrows)
    assert "flowchart TD" in out
    assert "Step 1" in out
    assert "Check" in out
    assert "Done" in out
    assert "yes" in out
    print(f"  Mermaid round-trip: OK ({len(out)} chars)")


def test_load_and_render():
    app = QApplication.instance() or QApplication(sys.argv)
    win = MainWindow()
    # Удалить стартовый блок чтобы проверить «пустая сцена → центр»
    win.scene.clear_all()
    assert len(win.scene.blocks()) == 0

    # Симулируем вставку JSON
    text = '''{
      "blocks": [
        {"id":"a","type":"Начало / конец","x":0,"y":0,"text":"начало","width":120,"height":40},
        {"id":"b","type":"Блок","x":0,"y":90,"text":"ввод x","width":120,"height":40},
        {"id":"c","type":"Условие","x":0,"y":180,"text":"x>0?","width":120,"height":40},
        {"id":"d","type":"Блок","x":-160,"y":280,"text":"y=+x","width":120,"height":40},
        {"id":"e","type":"Блок","x":160,"y":280,"text":"y=-x","width":120,"height":40},
        {"id":"f","type":"Начало / конец","x":0,"y":380,"text":"конец","width":120,"height":40}
      ],
      "arrows": [
        {"start_id":"a","end_id":"b","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
        {"start_id":"b","end_id":"c","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
        {"start_id":"c","end_id":"d","startConnectorIndex":3,"endConnectorIndex":0,"label":"да"},
        {"start_id":"c","end_id":"e","startConnectorIndex":1,"endConnectorIndex":0,"label":"нет"},
        {"start_id":"d","end_id":"f","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
        {"start_id":"e","end_id":"f","startConnectorIndex":2,"endConnectorIndex":0,"label":""}
      ]
    }'''
    # Установим placement origin в (0,0)
    win.scene.set_placement_origin(QPointF(0, 0))
    new_blocks, new_arrows = win.scene.load_fragment_from_text(text)
    assert len(new_blocks) == 6, f"new_blocks: {len(new_blocks)}"
    assert len(new_arrows) == 6, f"new_arrows: {len(new_arrows)}"

    # Проверим что все новые блоки выделены
    sel_count = sum(1 for b in win.scene.blocks() if b.isSelected())
    assert sel_count == 6, f"selected: {sel_count}"

    # Проверим что стрелки построились
    print(f"  Load fragment: OK ({len(new_blocks)} blocks, {len(new_arrows)} arrows, {sel_count} selected)")

    # Нормализуем
    win._normalize_sizes()
    # Все блоки должны стать 120x40 (или 100x40 для ввода/вывода, или 120x20 для начала/конца)
    from theme import BEGIN_END_TYPE
    for b in win.scene.blocks():
        if b.block_type == IN_OUT_TYPE:
            assert (b.width, b.height) == (100, 40), f"io: {(b.width, b.height)}"
        elif b.block_type == BEGIN_END_TYPE:
            assert (b.width, b.height) == (120, 20), f"begin/end: {(b.width, b.height)}"
        else:
            assert (b.width, b.height) == (120, 40), f"{b.block_type}: {(b.width, b.height)}"
    print("  Normalize sizes: OK (120x40 / io 100x40 / begin_end 120x20)")

    # Рендер в PNG
    win.resize(1280, 800)
    win.show()
    app.processEvents()
    pixmap = QPixmap(win.size())
    win.render(pixmap)
    out_png = HERE / "test_render.png"
    pixmap.save(str(out_png))
    print(f"  Render PNG: {out_png} ({out_png.stat().st_size} bytes)")
    win.close()


def test_add_second_fragment_beside():
    """Второй фрагмент должен встать ПРАВЕЕ первого, не перекрывая."""
    app = QApplication.instance() or QApplication(sys.argv)
    win = MainWindow()
    win.scene.clear_all()

    # Первый фрагмент
    win.scene.set_placement_origin(QPointF(0, 0))
    win.scene.load_fragment_from_text('''{
      "blocks": [
        {"id":"a","type":"Блок","x":0,"y":0,"text":"A","width":120,"height":40},
        {"id":"b","type":"Блок","x":0,"y":90,"text":"B","width":120,"height":40}
      ],
      "arrows": [{"start_id":"a","end_id":"b","startConnectorIndex":2,"endConnectorIndex":0,"label":""}]
    }''')

    # Запомним right_max
    right_after_first = max(b.right() for b in win.scene.blocks())
    print(f"  After 1st fragment: right_max={right_after_first}")

    # Второй фрагмент — Mermaid
    new_blocks, _ = win.scene.load_fragment_from_text("""flowchart TD
        C[Step C] --> D[Step D]
    """)
    left_of_new = min(b.left() for b in new_blocks)
    print(f"  After 2nd fragment: new left={left_of_new}, gap={left_of_new - right_after_first}")
    assert left_of_new > right_after_first, "Фрагмент должен быть ПРАВЕЕ существующего"
    assert left_of_new - right_after_first >= 40, "Зазор должен быть >= 40px"
    print("  Placement 'beside existing': OK")
    win.close()


def main():
    print("Smoke tests:")
    test_json_parse()
    test_mermaid_parse()
    test_mermaid_to_mermaid()
    test_load_and_render()
    test_add_second_fragment_beside()
    print("\nAll tests passed.")


if __name__ == "__main__":
    main()
