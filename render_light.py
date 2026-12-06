"""Рендер скриншота: светлая тема + палитра слева + блоки + стрелки."""
import os, sys
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF, Qt, QRectF
from PySide6.QtGui import QPixmap

app = QApplication(sys.argv)
from main import MainWindow

win = MainWindow()
win.scene.clear_all()
text = '''{
  "blocks": [
    {"id":"a","type":"Начало / конец","x":0,"y":0,"text":"начало","width":120,"height":40},
    {"id":"b","type":"Ввод / вывод","x":0,"y":90,"text":"ввести x, y","width":120,"height":40},
    {"id":"c","type":"Условие","x":0,"y":180,"text":"x > y?","width":120,"height":40},
    {"id":"d","type":"Блок","x":-160,"y":280,"text":"max = x","width":120,"height":40},
    {"id":"e","type":"Блок","x":160,"y":280,"text":"max = y","width":120,"height":40},
    {"id":"f","type":"Подпрограмма","x":0,"y":380,"text":"печать(max)","width":120,"height":40},
    {"id":"g","type":"Начало / конец","x":0,"y":480,"text":"конец","width":120,"height":40}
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

# Зум проверка: 3x zoom_in → индикатор должен показать 1.73×
win.view.zoom_in()
win.view.zoom_in()
win.view.zoom_in()  # ~1.728x
print(f"current scale: {win.view.current_scale():.3f}")
print(f"zoom label text: {win._zoom_label.text()}")

# Сброс к 1:1 для финального скриншота
win.view.zoom_reset()

win.resize(1400, 900)
win.show()
app.processEvents()
# Центрируем на середине схемы (y=240), чтобы видеть и верх (начало) и низ (конец)
win.view.centerOn(QPointF(0, 240))
app.processEvents()
print(f"after centerOn scale: {win.view.current_scale():.3f}, zoom_label: {win._zoom_label.text()}")
p = QPixmap(win.size())
win.render(p)
p.save(str(HERE / "screenshot_light.png"))
print("saved screenshot_light.png")
win.close()
