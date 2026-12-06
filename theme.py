"""Цвета, константы и маппинг типов блоков.

Все значения взяты из оригинального index.html (programforyou BlockDiagramRedactor)
и приведены к PySide6/Qt. Это делает визуальный стиль точным клоном.
"""

from PySide6.QtGui import QColor, QFont

GRID_SIZE = 20  # увеличен вдвое от оригинала (оригинал 10) — по требованию пользователя
CANVAS_OFFSET = 0  # в оригинале 58 (под верхнее меню); в нативе нам не нужно

# Типы блоков — СТРОКИ, как в оригинале (const BLOCK_TYPE='Блок' и т.д.)
BLOCK_TYPE = "Блок"                    # прямоугольник (process)
CONDITION_TYPE = "Условие"             # ромб (decision)
BEGIN_END_TYPE = "Начало / конец"      # овал/stadium (terminal)
PROCEDURE_TYPE = "Подпрограмма"        # прямоугольник с двумя боковыми полосами
IN_OUT_TYPE = "Ввод / вывод"           # параллелограмм
DISPLAY_TYPE = "Дисплей"               # как ввод/вывод, другая сторона
FOR_LOOP_TYPE = "Цикл for"             # шестиугольник
FOR_LOOP_BEGIN_TYPE = "Цикл for начало"
FOR_LOOP_END_TYPE = "Цикл for конец"
LABEL_TYPE = "Ссылка"                  # маленький круг
TEXT_TYPE = "Текст / комментарий"      # без рамки

ALL_BLOCK_TYPES = [
    BLOCK_TYPE, CONDITION_TYPE, BEGIN_END_TYPE, PROCEDURE_TYPE,
    IN_OUT_TYPE, DISPLAY_TYPE, FOR_LOOP_TYPE,
    FOR_LOOP_BEGIN_TYPE, FOR_LOOP_END_TYPE,
    LABEL_TYPE, TEXT_TYPE,
]

# Соответствие тип -> (default_w, default_h) из оригинала
DEFAULT_SIZES = {
    BLOCK_TYPE:         (100, 40),
    CONDITION_TYPE:     (100, 40),
    BEGIN_END_TYPE:     (100, 30),
    PROCEDURE_TYPE:     (100, 40),
    IN_OUT_TYPE:        (120, 40),
    DISPLAY_TYPE:       (120, 40),
    FOR_LOOP_TYPE:      (100, 40),
    FOR_LOOP_BEGIN_TYPE:(100, 40),
    FOR_LOOP_END_TYPE:  (100, 40),
    LABEL_TYPE:         (30, 30),
    TEXT_TYPE:          (80, 20),
}

# Размеры по кнопке «нормализовать»: всё 120x40, ввод/вывод и дисплей — 100x40.
# Начало/конец — в 2 раза ниже (высота 20 вместо 40) — по требованию пользователя.
NORMALIZE_SIZES = {
    BLOCK_TYPE:         (120, 40),
    CONDITION_TYPE:     (120, 40),
    BEGIN_END_TYPE:     (120, 20),    # в 2 раза ниже
    PROCEDURE_TYPE:     (120, 40),
    IN_OUT_TYPE:        (100, 40),
    DISPLAY_TYPE:       (100, 40),
    FOR_LOOP_TYPE:      (120, 40),
    FOR_LOOP_BEGIN_TYPE:(120, 40),
    FOR_LOOP_END_TYPE:  (120, 40),
    LABEL_TYPE:         (40, 40),     # иначе круг слишком мелкий
    TEXT_TYPE:          (120, 40),
}

# Индексы коннекторов — как в оригинале (TOP_CONNECTOR=0 и т.д.)
TOP_CONNECTOR = 0
RIGHT_CONNECTOR = 1
BOTTOM_CONNECTOR = 2
LEFT_CONNECTOR = 3

# Сторона -> (dx, dy) в долях ширины/высоты блока
# (в оригинале Connector(this, 0, -0.5) и т.д.)
CONNECTOR_VEC = {
    TOP_CONNECTOR:    (0.0,  -0.5),
    RIGHT_CONNECTOR:  ( 0.5,  0.0),
    BOTTOM_CONNECTOR: (0.0,   0.5),
    LEFT_CONNECTOR:   (-0.5,  0.0),
}

# Тёмная/светлая тема — индекс 0 = dark, 1 = light (как DARK_THEME=1 в оригинале)
class Theme:
    def __init__(self, dark: bool = True):
        self.dark = dark
        idx = 0 if dark else 1
        # Все цвета из оригинальных const ..._COLOR=[dark, light]
        self.background       = QColor("#2b2b2b" if dark else "#ffffff")
        self.grid_minor       = QColor("#383838" if dark else "#f0f0f0")
        self.grid_major       = QColor("#404040" if dark else "#e0e0e0")
        self.block_line       = QColor("#bbbbbb" if dark else "#000000")
        self.block_background = QColor("#2a2a2a" if dark else "#ffffff")
        self.block_point      = QColor("#888888")
        self.block_connector  = QColor("#bbbbbb" if dark else "#777777")
        self.active_block     = QColor("#4caf50" if dark else "#11ff11")
        self.active_connector = QColor("#00ff00")
        self.hover_connector  = QColor("#3e86a0" if dark else "#ffffff")
        self.arrow_color      = QColor("#a9b7c6" if dark else "#000000")
        self.arrow_active     = QColor("#4caf50" if dark else "#11ff11")
        self.text_color       = QColor("#ffffff" if dark else "#000000")
        self.menu_text        = QColor("#bbbbbb" if dark else "#000000")
        self.selection_rect   = QColor(96, 157, 171, 80)
        self.selection_border = QColor("#609dab")

    # Шрифт блока: оригинал const BLOCK_FONT='sans-serif', BLOCK_FONT_SIZE=14
    def block_font(self, size: int = 14, bold: bool = False, italic: bool = False) -> QFont:
        f = QFont("Helvetica", size)
        f.setBold(bold)
        f.setItalic(italic)
        return f


# Текущая глобальная тема — ТОЛЬКО светлая (по требованию пользователя)
_THEME: Theme = Theme(dark=False)

def theme() -> Theme:
    return _THEME

def set_theme(dark: bool):
    # Тема зафиксирована на светлой; вызов игнорируется.
    global _THEME
    _THEME = Theme(dark=False)
