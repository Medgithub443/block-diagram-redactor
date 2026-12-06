"""Финальный рендер: светлая тема, палитра с превью форм,
ортогональные стрелки, порты скрыты (показываются только на одном блоке
для демонстрации), dock-окно ввода открыто."""
import os, sys
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QPixmap

app = QApplication(sys.argv)
from main import MainWindow

win = MainWindow()
win.scene.clear_all()
text = '''{
  "blocks": [
    {"id":"a","type":"Начало / конец","x":0,"y":0,"text":"начало","width":120,"height":40},
    {"id":"b","type":"Ввод / вывод","x":0,"y":100,"text":"ввести x, y","width":120,"height":40},
    {"id":"c","type":"Условие","x":0,"y":200,"text":"x > y?","width":120,"height":40},
    {"id":"d","type":"Блок","x":-200,"y":320,"text":"max = x","width":120,"height":40},
    {"id":"e","type":"Блок","x":200,"y":320,"text":"max = y","width":120,"height":40},
    {"id":"f","type":"Подпрограмма","x":0,"y":440,"text":"печать(max)","width":120,"height":40},
    {"id":"g","type":"Начало / конец","x":0,"y":560,"text":"конец","width":120,"height":40}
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
# Снять выделение, портов не будет видно (только при hover)
for b in win.scene.blocks(): b.setSelected(False)
for a in win.scene.arrows(): a.setSelected(False)

# Открыть dock-окно ввода
win._toggle_input_dock()

# Зум проверка
win.view.zoom_in()
win.view.zoom_in()  # 1.44x
print(f"scale: {win.view.current_scale():.3f}, label: {win._zoom_label.text()}")

win.resize(1400, 900)
win.show()
app.processEvents()
win.view.centerOn(QPointF(0, 280))
app.processEvents()
p = QPixmap(win.size())
win.render(p)
p.save(str(HERE / "screenshot_v3.png"))
print("saved screenshot_v3.png")
