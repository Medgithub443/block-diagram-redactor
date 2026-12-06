"""Финальный рендер: проверить сетку 20px, ортогональные стрелки, отсутствие точек."""
import os, sys
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF
from PySide6.QtGui import QPixmap

app = QApplication(sys.argv)
from main import MainWindow
from theme import GRID_SIZE
print(f"GRID_SIZE = {GRID_SIZE}")

win = MainWindow()
win.scene.clear_all()
text = '''{
  "blocks": [
    {"id":"a","type":"Начало / конец","x":0,"y":0,"text":"начало","width":120,"height":40},
    {"id":"b","type":"Ввод / вывод","x":0,"y":120,"text":"ввести x, y","width":120,"height":40},
    {"id":"c","type":"Условие","x":0,"y":240,"text":"x > y?","width":120,"height":40},
    {"id":"d","type":"Блок","x":-220,"y":380,"text":"max = x","width":120,"height":40},
    {"id":"e","type":"Блок","x":220,"y":380,"text":"max = y","width":120,"height":40},
    {"id":"f","type":"Подпрограмма","x":0,"y":520,"text":"печать(max)","width":120,"height":40},
    {"id":"g","type":"Начало / конец","x":0,"y":660,"text":"конец","width":120,"height":40}
  ],
  "arrows": [
    {"start_id":"a","end_id":"b","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
    {"start_id":"b","end_id":"c","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
    {"start_id":"c","end_id":"d","startConnectorIndex":3,"endConnectorIndex":0,"label":"да"},
    {"start_id":"c","end_id":"e","startConnectorIndex":1,"endConnectorIndex":0,"label":"нет"},
    {"start_id":"d","end_id":"f","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
    {"start_id":"e","end_id":"f","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
    {"start_id":"f","end_id":"g","startConnectorIndex":2,"endConnectorIndex":0,"label":""}
  ]
}'''
win.scene.set_placement_origin(QPointF(0, 0))
win.scene.load_fragment_from_text(text)
for b in win.scene.blocks(): b.setSelected(False)
for a in win.scene.arrows(): a.setSelected(False)

win.resize(1400, 900)
win.show()
app.processEvents()
win.view.centerOn(QPointF(0, 330))
app.processEvents()
p = QPixmap(win.size())
win.render(p)
p.save(str(HERE / "screenshot_v4.png"))
print("saved screenshot_v4.png")
