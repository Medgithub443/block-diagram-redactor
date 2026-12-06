"""BlockDiagramDesktop — точка входа.

Layout:
- Сверху: компактный тулбар с SVG-иконками
- Слева: палитра блоков с превью форм + кнопка «JSON / Mermaid»
- Центр: холст со светлой темой и сеткой (GRID_SIZE = 20)
- Снизу: статус-строка с индикатором масштаба
- Справа (опционально, по кнопке в палитре): dock-окно ввода JSON/Mermaid
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, QSize, QPointF, QRectF, QRect
from PySide6.QtGui import (
    QAction, QIcon, QPalette, QColor, QFont, QPen, QBrush,
    QPainter, QPainterPath, QPolygonF, QPixmap,
    QClipboard, QGuiApplication, QShortcut,
    QKeySequence as KS,
)
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QGraphicsView, QToolBar, QStatusBar,
    QFileDialog, QMessageBox, QLabel, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QDockWidget, QPlainTextEdit, QFrame, QSizePolicy,
    QInputDialog, QMenu, QDialog, QCheckBox,
)

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from theme import (
    theme, set_theme, ALL_BLOCK_TYPES, BLOCK_TYPE, CONDITION_TYPE,
    BEGIN_END_TYPE, IN_OUT_TYPE, PROCEDURE_TYPE, DISPLAY_TYPE,
    FOR_LOOP_TYPE, FOR_LOOP_BEGIN_TYPE, FOR_LOOP_END_TYPE,
    LABEL_TYPE, TEXT_TYPE,
    NORMALIZE_SIZES, DEFAULT_SIZES, GRID_SIZE,
    TOP_CONNECTOR, RIGHT_CONNECTOR, BOTTOM_CONNECTOR, LEFT_CONNECTOR,
)
from scene import DiagramScene
from view import DiagramView
from items import BlockItem, ArrowItem, snap
from commands import (
    AddBlocksCommand, NormalizeSizesCommand, DeleteSelectedCommand,
    MoveBlocksCommand,
)
from ai_stub import get_agent
from parsers import to_mermaid

ICON_DIR = HERE / "resources" / "icons"


def icon(name: str) -> QIcon:
    p = ICON_DIR / name
    if p.exists():
        return QIcon(str(p))
    return QIcon()


# ----------------------------------------------------------------------
# Превью формы блока для палитры
# ----------------------------------------------------------------------

def draw_block_preview(painter: QPainter, type_str: str, rect: QRectF):
    """Нарисовать мини-превью формы блока (для кнопок палитры)."""
    from items import (
        IN_OUT_DX, PROCEDURE_DX, FOR_LOOP_DX,
    )
    w, h = rect.width(), rect.height()
    x0, y0 = rect.x(), rect.y()
    pen = QPen(QColor("#000000"), 1.5)
    painter.setPen(pen)
    painter.setBrush(QBrush(QColor("#ffffff")))
    painter.setRenderHint(QPainter.Antialiasing, True)

    if type_str == BLOCK_TYPE or type_str == TEXT_TYPE:
        painter.drawRect(rect)

    elif type_str == PROCEDURE_TYPE:
        painter.drawRect(rect)
        painter.setPen(QPen(QColor("#000000"), 1))
        dx = (w * PROCEDURE_DX) / 100
        painter.drawLine(QPointF(x0+dx, y0), QPointF(x0+dx, y0+h))
        painter.drawLine(QPointF(x0+w-dx, y0), QPointF(x0+w-dx, y0+h))

    elif type_str == CONDITION_TYPE:
        cx, cy = x0 + w/2, y0 + h/2
        poly = QPolygonF([
            QPointF(cx, y0), QPointF(x0+w, cy),
            QPointF(cx, y0+h), QPointF(x0, cy),
        ])
        painter.drawPolygon(poly)

    elif type_str == BEGIN_END_TYPE:
        r = min(h/2, 8)
        painter.drawRoundedRect(rect, r, r)

    elif type_str == IN_OUT_TYPE:
        dx = min(w * 0.2, 8)
        poly = QPolygonF([
            QPointF(x0+dx, y0), QPointF(x0+w, y0),
            QPointF(x0+w-dx, y0+h), QPointF(x0, y0+h),
        ])
        painter.drawPolygon(poly)

    elif type_str == DISPLAY_TYPE:
        dx = min(w * 0.2, 8)
        poly = QPolygonF([
            QPointF(x0, y0), QPointF(x0+w-dx, y0),
            QPointF(x0+w, y0+h), QPointF(x0+dx, y0+h),
        ])
        painter.drawPolygon(poly)

    elif type_str in (FOR_LOOP_TYPE, FOR_LOOP_BEGIN_TYPE, FOR_LOOP_END_TYPE):
        dx = min(w * 0.15, 6)
        poly = QPolygonF([
            QPointF(x0+dx, y0), QPointF(x0+w-dx, y0),
            QPointF(x0+w, y0+h/2),
            QPointF(x0+w-dx, y0+h), QPointF(x0+dx, y0+h),
            QPointF(x0, y0+h/2),
        ])
        painter.drawPolygon(poly)

    elif type_str == LABEL_TYPE:
        r = min(w, h) / 2
        painter.drawEllipse(QPointF(x0+w/2, y0+h/2), r, r)

    else:
        painter.drawRect(rect)


class BlockPreviewButton(QWidget):
    """Кнопка палитры: слева мини-превью формы, справа название типа."""

    def __init__(self, type_str: str, label: str, on_click):
        super().__init__()
        self._type = type_str
        self._label = label
        self._on_click = on_click
        self.setFixedHeight(36)
        self.setCursor(Qt.PointingHandCursor)
        self._hover = False

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._on_click(self._type)

    def enterEvent(self, event):
        self._hover = True
        self.update()

    def leaveEvent(self, event):
        self._hover = False
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        bg = QColor("#e6f4ff") if self._hover else QColor("#f8f8f8")
        border = QColor("#2196f3") if self._hover else QColor("#cccccc")
        p.setBrush(QBrush(bg))
        p.setPen(QPen(border, 1))
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 3, 3)

        # Превью формы слева 30x24
        preview_rect = QRectF(4, 6, 30, 24)
        draw_block_preview(p, self._type, preview_rect)

        # Название справа
        p.setPen(QPen(QColor("#000000")))
        p.setFont(QFont("Helvetica", 10))
        text_rect = QRectF(40, 0, self.width() - 44, self.height())
        p.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, self._label)


class BlockPalette(QWidget):
    """Левая панель: список типов блоков + кнопка ввода JSON/Mermaid."""

    def __init__(self, on_add_block, on_open_input, parent=None):
        super().__init__(parent)
        self._on_add_block = on_add_block
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(3)

        title = QLabel("Блоки")
        title.setStyleSheet("font-weight: bold; padding: 2px; color: #000;")
        layout.addWidget(title)

        items = [
            (BLOCK_TYPE,          "Блок"),
            (CONDITION_TYPE,      "Условие"),
            (BEGIN_END_TYPE,      "Начало / конец"),
            (PROCEDURE_TYPE,      "Подпрограмма"),
            (IN_OUT_TYPE,         "Ввод / вывод"),
            (DISPLAY_TYPE,        "Дисплей"),
            (FOR_LOOP_TYPE,       "Цикл for"),
            (FOR_LOOP_BEGIN_TYPE, "Цикл for (нач.)"),
            (FOR_LOOP_END_TYPE,   "Цикл for (кон.)"),
            (LABEL_TYPE,          "Ссылка"),
            (TEXT_TYPE,           "Текст"),
        ]

        for type_str, label in items:
            btn = BlockPreviewButton(type_str, label, on_add_block)
            layout.addWidget(btn)

        layout.addStretch(1)

        # Заметная кнопка ввода JSON/Mermaid
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: #c0c0c0;")
        layout.addWidget(sep)

        title2 = QLabel("Импорт")
        title2.setStyleSheet("font-weight: bold; padding: 2px; color: #000;")
        layout.addWidget(title2)

        input_btn = QPushButton("JSON / Mermaid")
        input_btn.setIcon(icon("upload.svg"))
        input_btn.setIconSize(QSize(16, 16))
        input_btn.setToolTip("Открыть окно ввода JSON или Mermaid (Ctrl+I)")
        input_btn.setStyleSheet("""
            QPushButton {
                text-align: left;
                padding: 8px 10px;
                border: 1px solid #2196f3;
                background: #2196f3;
                color: white;
                font-weight: bold;
                font-size: 12px;
                border-radius: 3px;
            }
            QPushButton:hover { background: #1976d2; }
            QPushButton:pressed { background: #0d47a1; }
        """)
        input_btn.clicked.connect(on_open_input)
        layout.addWidget(input_btn)

        hint = QLabel(
            "<small style='color:#666'>"
            "Клик по типу — добавить в центр.<br>"
            "Потяните за точку на стороне блока,<br>"
            "чтобы соединить с другим блоком.<br>"
            "Тяни за синий квадратик на углу —<br>"
            "менять размер."
            "</small>"
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)


# ----------------------------------------------------------------------
# Dock-окно ввода JSON / Mermaid — внутри программы
# ----------------------------------------------------------------------

class InputDock(QDockWidget):
    """Окно ввода, встраиваемое в главное окно как док-панель."""

    def __init__(self, scene, view, parent=None):
        super().__init__("JSON / Mermaid ввод", parent)
        self.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea
                             | Qt.BottomDockWidgetArea | Qt.TopDockWidgetArea)
        self._scene = scene
        self._view = view

        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(4)

        hint = QLabel(
            "Вставьте JSON (родной формат) или Mermaid.\n"
            "Нажмите «Ввод» — фрагмент добавится рядом с существующими\n"
            "блоками и выделится. Если поле пусто — в центре экрана."
        )
        hint.setStyleSheet("color: #666; font-size: 11px;")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText(
            '{ "blocks": [...], "arrows": [...] }\n\n# или Mermaid:\nflowchart TD\n  A[Шаг 1] --> B{Условие?}\n  B -->|да| C[Результат]'
        )
        f = QFont("Consolas", 10)
        f.setStyleHint(QFont.Monospace)
        self.editor.setFont(f)
        lay.addWidget(self.editor, 1)

        self.status = QLabel("Готово к вставке.")
        self.status.setStyleSheet("color: #666; font-size: 11px;")
        lay.addWidget(self.status)

        row = QHBoxLayout()
        btn_paste = QPushButton("Из буфера")
        btn_paste.clicked.connect(self._paste_from_clipboard)
        row.addWidget(btn_paste)

        btn_clear = QPushButton("Очистить")
        btn_clear.clicked.connect(self.editor.clear)
        row.addWidget(btn_clear)

        row.addStretch(1)

        self.cb_replace = QCheckBox("Зам.")
        self.cb_replace.setToolTip("Заменить всю схему (а не добавить рядом)")
        row.addWidget(self.cb_replace)

        self.btn_load = QPushButton("Ввод")
        self.btn_load.clicked.connect(self._do_load)
        row.addWidget(self.btn_load)

        lay.addLayout(row)

        self.setWidget(central)
        self._apply_styles()

    def _apply_styles(self):
        self.setStyleSheet("""
            QDockWidget { font-weight: bold; color: #000; }
            QPlainTextEdit {
                border: 1px solid #c0c0c0;
                background: #ffffff;
                color: #000;
            }
            QPushButton {
                padding: 4px 10px; border: 1px solid #c0c0c0;
                background: #f0f0f0; color: #000;
            }
            QPushButton:hover { background: #e0e0e0; }
            QCheckBox { color: #000; }
            QLabel { color: #000; }
        """)

    def _paste_from_clipboard(self):
        text = QGuiApplication.clipboard().text()
        if text:
            self.editor.setPlainText(text)
            self._set_status("Вставлено из буфера.", False)

    def _do_load(self):
        text = self.editor.toPlainText().strip()
        if not text:
            self._set_status("Поле ввода пустое.", True)
            return

        center = self._view.viewport_center_scene()
        self._scene.set_placement_origin(QPointF(center.x(), center.y()))

        if self.cb_replace.isChecked():
            self._scene.clear_all()

        try:
            new_blocks, new_arrows = self._scene.load_fragment_from_text(text)
        except ValueError as e:
            self._set_status(str(e), True)
            return
        except Exception as e:
            self._set_status(f"Ошибка: {e}", True)
            return

        if not new_blocks:
            self._set_status("Не найдено ни одного блока.", True)
            return

        bbox: QRectF = new_blocks[0].sceneBoundingRect()
        for b in new_blocks[1:]:
            bbox = bbox.united(b.sceneBoundingRect())
        for a in new_arrows:
            bbox = bbox.united(a.sceneBoundingRect())
        self._view.jump_to(bbox.center())
        self._set_status(
            f"Добавлено: {len(new_blocks)} блок(ов), {len(new_arrows)} стрел(ок).",
            False
        )

    def _set_status(self, msg: str, error: bool):
        color = "#d32f2f" if error else "#2e7d32"
        self.status.setText(msg)
        self.status.setStyleSheet(f"color: {color}; font-size: 11px;")
        self.editor.setStyleSheet(
            "QPlainTextEdit { border: 1px solid #d32f2f; }" if error
            else "QPlainTextEdit { border: 1px solid #c0c0c0; background: #ffffff; color: #000; }"
        )

    def open_with_text(self, text: str):
        self.editor.setPlainText(text)
        self.show()
        self.raise_()


# ----------------------------------------------------------------------
# Главное окно
# ----------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Редактор блок-схем")
        self.resize(1280, 800)

        self._apply_app_palette()

        # Сцена и view
        self.scene = DiagramScene(self)
        self.view = DiagramView(self.scene, self)
        self.setCentralWidget(self.view)

        # Undo stack
        from PySide6.QtGui import QUndoStack
        self.undo_stack = QUndoStack(self)
        self.undo_stack.setUndoLimit(200)

        # Dock-окно ввода JSON/Mermaid
        self.input_dock = InputDock(self.scene, self.view, self)
        self.addDockWidget(Qt.RightDockWidgetArea, self.input_dock)
        self.input_dock.hide()  # скрыто по умолчанию — открывается кнопкой

        # Тулбар
        self._build_toolbar()
        # Палитра слева
        self._build_palette()
        # Статус-бар
        self._build_statusbar()
        self.view.scale_changed.connect(self._on_scale_changed)
        self.view.cursor_moved.connect(self._on_cursor_moved)
        self.view.blocks_moved.connect(self._on_blocks_moved)
        self.scene.selectionChanged.connect(self._update_counts)
        self.scene.changed.connect(lambda: self._update_counts())
        self._build_shortcuts()

        # Стартовый блок «Начало»
        start = BlockItem(
            x=0, y=0, text="начало", width=120, height=40,
            type=BEGIN_END_TYPE,
        )
        self.scene.add_block_item(start)
        self.view.centerOn(QPointF(0, 0))

    def _apply_app_palette(self):
        app = QApplication.instance()
        pal = QPalette()
        pal.setColor(QPalette.Window, QColor("#f5f5f5"))
        pal.setColor(QPalette.WindowText, QColor("#000000"))
        pal.setColor(QPalette.Base, QColor("#ffffff"))
        pal.setColor(QPalette.AlternateBase, QColor("#fafafa"))
        pal.setColor(QPalette.Text, QColor("#000000"))
        pal.setColor(QPalette.Button, QColor("#e8e8e8"))
        pal.setColor(QPalette.ButtonText, QColor("#000000"))
        pal.setColor(QPalette.Highlight, QColor("#2196f3"))
        pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
        pal.setColor(QPalette.ToolTipBase, QColor("#ffffdc"))
        pal.setColor(QPalette.ToolTipText, QColor("#000000"))
        app.setPalette(pal)
        app.setFont(QFont("Helvetica", 10))
        set_theme(False)
        # Глобальный стиль: явный чёрный текст в QMenu и всех диалогах
        app.setStyleSheet("""
            QMenu {
                background: #ffffff;
                color: #000000;
                border: 1px solid #c0c0c0;
            }
            QMenu::item {
                color: #000000;
                background: transparent;
                padding: 6px 24px;
            }
            QMenu::item:selected {
                background: #2196f3;
                color: #ffffff;
            }
            QMenu::separator {
                height: 1px;
                background: #c0c0c0;
                margin: 4px 8px;
            }
            QDialog {
                background: #ffffff;
                color: #000000;
            }
            QDialog QLabel {
                color: #000000;
                background: transparent;
            }
            QDialog QComboBox {
                background: #ffffff;
                color: #000000;
                border: 1px solid #c0c0c0;
                padding: 4px 8px;
            }
            QDialog QComboBox QAbstractItemView {
                background: #ffffff;
                color: #000000;
                selection-background-color: #2196f3;
                selection-color: #ffffff;
            }
            QDialog QPushButton {
                background: #f0f0f0;
                color: #000000;
                border: 1px solid #c0c0c0;
                padding: 6px 16px;
            }
            QDialog QPushButton:hover {
                background: #e0e0e0;
            }
            QDialog QPushButton:default {
                background: #2196f3;
                color: #ffffff;
            }
            QInputDialog {
                background: #ffffff;
                color: #000000;
            }
            QInputDialog QLabel {
                color: #000000;
            }
            QInputDialog QLineEdit {
                background: #ffffff;
                color: #000000;
                border: 1px solid #c0c0c0;
                padding: 4px;
            }
            QInputDialog QComboBox {
                background: #ffffff;
                color: #000000;
                border: 1px solid #c0c0c0;
                padding: 4px;
            }
            QInputDialog QComboBox QAbstractItemView {
                background: #ffffff;
                color: #000000;
                selection-background-color: #2196f3;
                selection-color: #ffffff;
            }
            QInputDialog QPushButton {
                background: #f0f0f0;
                color: #000000;
                border: 1px solid #c0c0c0;
                padding: 6px 16px;
            }
            QInputDialog QPushButton:default {
                background: #2196f3;
                color: #ffffff;
            }
        """)

    def _build_toolbar(self):
        tb = QToolBar("Главная", self)
        tb.setIconSize(QSize(24, 24))
        tb.setMovable(False)
        tb.setStyleSheet("""
            QToolBar { background: #f0f0f0; border-bottom: 1px solid #c0c0c0; padding: 2px; }
            QToolBar QToolButton { padding: 4px 6px; border: none; border-radius: 3px; color: #000; }
            QToolBar QToolButton:hover { background: #d0e4ff; }
            QToolBar QToolButton:pressed { background: #a8c8ff; }
        """)
        self.addToolBar(Qt.TopToolBarArea, tb)

        # Кнопка «JSON / Mermaid» — заметная, в самом начале
        act_input = QAction(icon("upload.svg"), "JSON / Mermaid", self)
        act_input.setShortcut("Ctrl+I")
        act_input.setToolTip("Открыть окно ввода JSON/Mermaid (Ctrl+I)")
        act_input.triggered.connect(self._toggle_input_dock)
        tb.addAction(act_input)

        tb.addSeparator()

        act_undo = QAction(icon("undo.svg"), "Отменить", self)
        act_undo.setShortcut("Ctrl+Z")
        act_undo.triggered.connect(self.undo_stack.undo)
        tb.addAction(act_undo)

        act_redo = QAction(icon("redo.svg"), "Повторить", self)
        act_redo.setShortcut("Ctrl+Y")
        act_redo.triggered.connect(self.undo_stack.redo)
        tb.addAction(act_redo)

        tb.addSeparator()

        act_zoom_in = QAction(icon("zoom_in.svg"), "Увеличить", self)
        act_zoom_in.setShortcut("Ctrl++")
        act_zoom_in.triggered.connect(self.view.zoom_in)
        tb.addAction(act_zoom_in)

        act_zoom_out = QAction(icon("zoom_out.svg"), "Уменьшить", self)
        act_zoom_out.setShortcut("Ctrl+-")
        act_zoom_out.triggered.connect(self.view.zoom_out)
        tb.addAction(act_zoom_out)

        act_zoom_reset = QAction(icon("grid.svg"), "1:1", self)
        act_zoom_reset.setToolTip("Сброс масштаба")
        act_zoom_reset.triggered.connect(self.view.zoom_reset)
        tb.addAction(act_zoom_reset)

        # Переключатель сетки
        self._act_toggle_grid = QAction(icon("grid.svg"), "Сетка", self)
        self._act_toggle_grid.setCheckable(True)
        self._act_toggle_grid.setChecked(True)
        self._act_toggle_grid.setShortcut("Ctrl+G")
        self._act_toggle_grid.setToolTip("Показать/скрыть сетку (Ctrl+G)")
        self._act_toggle_grid.triggered.connect(self._toggle_grid)
        tb.addAction(self._act_toggle_grid)

        tb.addSeparator()

        act_normalize = QAction(icon("center_align.svg"), "Нормализовать", self)
        act_normalize.setShortcut("Ctrl+N")
        act_normalize.setToolTip("Все блоки → 120×40 (ввод/вывод — 100×40). Ctrl+N")
        act_normalize.triggered.connect(self._normalize_sizes)
        tb.addAction(act_normalize)

        tb.addSeparator()

        # Шрифт +/-
        act_font_up = QAction(icon("increase_font.svg"), "Шрифт +", self)
        act_font_up.setShortcut("Ctrl+>")
        act_font_up.setToolTip("Увеличить шрифт выделенного блока")
        act_font_up.triggered.connect(self._font_up)
        tb.addAction(act_font_up)

        act_font_dn = QAction(icon("decrease_font.svg"), "Шрифт −", self)
        act_font_dn.setShortcut("Ctrl+<")
        act_font_dn.setToolTip("Уменьшить шрифт выделенного блока")
        act_font_dn.triggered.connect(self._font_down)
        tb.addAction(act_font_dn)

        tb.addSeparator()

        act_delete = QAction(icon("trash.svg"), "Удалить", self)
        act_delete.setShortcut("Delete")
        act_delete.triggered.connect(self._delete_selected)
        tb.addAction(act_delete)

        tb.addSeparator()

        act_save_json = QAction(icon("download.svg"), "Сохранить", self)
        act_save_json.setShortcut("Ctrl+S")
        act_save_json.triggered.connect(self._save_json)
        tb.addAction(act_save_json)

        act_load_json = QAction(icon("upload.svg"), "Загрузить", self)
        act_load_json.setShortcut("Ctrl+O")
        act_load_json.triggered.connect(self._load_json)
        tb.addAction(act_load_json)

        act_export_mermaid = QAction(icon("change.svg"), "Mermaid", self)
        act_export_mermaid.triggered.connect(self._export_mermaid)
        tb.addAction(act_export_mermaid)

        act_export_png = QAction(icon("image.svg"), "PNG", self)
        act_export_png.setToolTip("Экспорт холста в PNG")
        act_export_png.triggered.connect(self._export_png)
        tb.addAction(act_export_png)

        tb.addSeparator()

        act_ai = QAction(icon("keyboard.svg"), "AI", self)
        act_ai.setToolTip("Заглушка AI-агента")
        act_ai.triggered.connect(self._ai_stub_dialog)
        tb.addAction(act_ai)

    def _build_palette(self):
        dock = QDockWidget("Палитра", self)
        dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        dock.setFeatures(QDockWidget.NoDockWidgetFeatures)
        dock.setMinimumWidth(190)
        dock.setMaximumWidth(220)
        # Убираем заголовок dock'а для компактности — оставляем только виджет
        dock.setTitleBarWidget(QWidget())
        palette = BlockPalette(self._add_block_at_center, self._toggle_input_dock, self)
        dock.setWidget(palette)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)

    def _build_statusbar(self):
        sb = QStatusBar(self)
        self.setStatusBar(sb)
        # Левая часть: подсказка
        sb.showMessage(
            "Готово.  Ctrl+I — окно ввода  •  двойной клик по блоку — редактировать текст  •  тяни синий квадратик для ресайза"
        )
        # Правая часть: координаты курсора, кол-во блоков/стрелок, масштаб
        self._coord_label = QLabel("Точка: (0, 0)")
        self._coord_label.setMinimumWidth(140)
        self._coord_label.setStyleSheet(
            "QLabel { padding: 2px 8px; color: #000; }"
        )
        sb.addPermanentWidget(self._coord_label)

        self._count_label = QLabel("Блоки: 0  Стрелки: 0")
        self._count_label.setStyleSheet(
            "QLabel { padding: 2px 8px; color: #000; }"
        )
        sb.addPermanentWidget(self._count_label)

        self._zoom_label = QLabel("1.00×")
        self._zoom_label.setMinimumWidth(60)
        self._zoom_label.setStyleSheet(
            "QLabel { padding: 2px 8px; background: #e0e0e0; color: #000; border-radius: 3px; }"
        )
        sb.addPermanentWidget(self._zoom_label)
        # Обновить счётчики сразу
        self._update_counts()

    def _build_shortcuts(self):
        sc = QShortcut(KS("Ctrl+Shift+V"), self)
        sc.activated.connect(self._quick_paste_from_clipboard)
        # Стандартные Ctrl-команды
        QShortcut(KS("Ctrl+C"), self).activated.connect(self._copy_selected)
        QShortcut(KS("Ctrl+V"), self).activated.connect(self._paste_clipboard)
        QShortcut(KS("Ctrl+X"), self).activated.connect(self._cut_selected)
        QShortcut(KS("Ctrl+A"), self).activated.connect(self._select_all)
        # Ctrl+Z / Ctrl+Y уже назначены в действиях undo/redo

    def _on_scale_changed(self, scale: float):
        self._zoom_label.setText(f"{scale:.2f}×")

    def _on_cursor_moved(self, scene_pt: QPointF):
        self._coord_label.setText(f"Точка: ({int(scene_pt.x())}, {int(scene_pt.y())})")

    def _on_blocks_moved(self, moved_blocks, delta):
        """Drag блоков завершён — создать undo-команду."""
        if moved_blocks and (abs(delta.x()) > 0.5 or abs(delta.y()) > 0.5):
            self.undo_stack.push(MoveBlocksCommand(self.scene, moved_blocks, delta))

    def _update_counts(self):
        n_b = len(self.scene.blocks())
        n_a = len(self.scene.arrows())
        self._count_label.setText(f"Блоки: {n_b}  Стрелки: {n_a}")

    def _toggle_grid(self):
        self.scene.set_show_grid(not self.scene.show_grid())
        self._act_toggle_grid.setChecked(self.scene.show_grid())

    # --- буфер обмена (внутренний) ------------------------------------
    def _copy_selected(self):
        """Копировать выделенные блоки + стрелки между ними во внутренний буфер."""
        sel_blocks = [b for b in self.scene.blocks() if b.isSelected()]
        if not sel_blocks:
            return
        sel_ids = set(id(b) for b in sel_blocks)
        # Стрелки: обе концевые точки в выделении
        sel_arrows = []
        for a in self.scene.arrows():
            if id(a.start_block) in sel_ids and id(a.end_block) in sel_ids:
                sel_arrows.append(a)
        # Сериализовать в JSON, положить во внутренний буфер
        block_index = {id(b): i for i, b in enumerate(sel_blocks)}
        blocks_data = [b.to_dict() for b in sel_blocks]
        arrows_data = []
        for a in sel_arrows:
            si = block_index.get(id(a.start_block), -1)
            ei = block_index.get(id(a.end_block), -1)
            nodes = a.nodes() if hasattr(a, "nodes") else []
            arrows_data.append({
                "startIndex": si, "endIndex": ei,
                "startConnectorIndex": a.start_side,
                "endConnectorIndex": a.end_side,
                "label": a.label(),
                "nodes": [{"x": int(p.x()), "y": int(p.y())} for p in nodes],
            })
        import json as _json
        self._clipboard = _json.dumps({
            "blocks": blocks_data, "arrows": arrows_data
        }, ensure_ascii=False)

    def _cut_selected(self):
        self._copy_selected()
        self._delete_selected()

    def _paste_clipboard(self):
        """Вставить из внутреннего буфера (если есть) или из системного (JSON/Mermaid)."""
        clip_text = getattr(self, "_clipboard", None)
        if clip_text:
            center = self.view.viewport_center_scene()
            self.scene.set_placement_origin(QPointF(center.x(), center.y()))
            try:
                new_blocks, new_arrows = self.scene.load_fragment_from_text(clip_text)
            except Exception as e:
                self.statusBar().showMessage(f"Вставка: {e}")
                return
            if new_blocks:
                from PySide6.QtCore import QRectF as _R
                bbox = new_blocks[0].sceneBoundingRect()
                for b in new_blocks[1:]:
                    bbox = bbox.united(b.sceneBoundingRect())
                self.view.jump_to(bbox.center())
            self.statusBar().showMessage(
                f"Вставлено: {len(new_blocks)} блок(ов), {len(new_arrows)} стрел(ок)."
            )
        else:
            # Если внутренний буфер пуст — пробуем системный (JSON/Mermaid)
            self._quick_paste_from_clipboard()

    def _select_all(self):
        for b in self.scene.blocks():
            b.setSelected(True)
        for a in self.scene.arrows():
            a.setSelected(True)

    # --- dock-окно ввода ---------------------------------------------
    def _toggle_input_dock(self):
        if self.input_dock.isVisible():
            self.input_dock.hide()
        else:
            self.input_dock.show()
            self.input_dock.raise_()

    def _quick_paste_from_clipboard(self):
        text = QGuiApplication.clipboard().text()
        if not text:
            self.statusBar().showMessage("Буфер обмена пуст.")
            return
        center = self.view.viewport_center_scene()
        self.scene.set_placement_origin(QPointF(center.x(), center.y()))
        try:
            new_blocks, new_arrows = self.scene.load_fragment_from_text(text)
        except ValueError as e:
            self.statusBar().showMessage(f"Ошибка: {e}")
            QMessageBox.warning(self, "Не удалось разобрать", str(e))
            return
        except Exception as e:
            self.statusBar().showMessage(f"Ошибка: {e}")
            return
        if not new_blocks:
            self.statusBar().showMessage("В буфере нет валидного JSON/Mermaid.")
            return
        bbox: QRectF = new_blocks[0].sceneBoundingRect()
        for b in new_blocks[1:]:
            bbox = bbox.united(b.sceneBoundingRect())
        for a in new_arrows:
            bbox = bbox.united(a.sceneBoundingRect())
        self.view.jump_to(bbox.center())
        self.statusBar().showMessage(
            f"Вставлено из буфера: {len(new_blocks)} блок(ов), {len(new_arrows)} стрелок."
        )

    def _add_block_at_center(self, type_str: str):
        center = self.view.mapToScene(self.view.viewport().rect().center())
        w, h = NORMALIZE_SIZES.get(type_str, (120, 40))
        b = BlockItem(
            x=snap(center.x()), y=snap(center.y()),
            text=self._default_text(type_str),
            type=type_str, width=w, height=h,
        )
        self.scene.clearSelection()
        self.scene.add_block_item(b)
        b.setSelected(True)
        self.undo_stack.push(AddBlocksCommand(self.scene, [b], []))
        self.view.centerOn(QPointF(b.center_x, b.center_y))

    def _default_text(self, type_str: str) -> str:
        defaults = {
            BEGIN_END_TYPE: "начало",
            IN_OUT_TYPE: "ввод",
            DISPLAY_TYPE: "вывод",
            FOR_LOOP_TYPE: "i от 1 до n",
            FOR_LOOP_BEGIN_TYPE: "i от 1 до n",
            FOR_LOOP_END_TYPE: "",
            LABEL_TYPE: "1",
            TEXT_TYPE: "комментарий",
            PROCEDURE_TYPE: "",
            CONDITION_TYPE: "?",
            BLOCK_TYPE: "",
        }
        return defaults.get(type_str, "")

    def _delete_selected(self):
        if not any(b.isSelected() for b in self.scene.blocks()) and \
           not any(a.isSelected() for a in self.scene.arrows()):
            return
        self.undo_stack.push(DeleteSelectedCommand(self.scene))

    def _normalize_sizes(self):
        if not self.scene.blocks():
            return
        self.undo_stack.push(NormalizeSizesCommand(self.scene))
        self.statusBar().showMessage(
            "Все блоки приведены к 120×40 (ввод/вывод — 100×40)."
        )

    def _font_up(self):
        for b in self.scene.blocks():
            if b.isSelected():
                b.set_font(size=min(24, b.font_size + 1))
        for a in self.scene.arrows():
            if a.isSelected():
                pass  # шрифт стрелок не меняем

    def _font_down(self):
        for b in self.scene.blocks():
            if b.isSelected():
                b.set_font(size=max(6, b.font_size - 1))

    def _export_png(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Экспорт PNG", "scheme.png", "PNG (*.png)"
        )
        if not path:
            return
        from PySide6.QtGui import QPixmap, QImage
        # Найти bbox всех блоков
        if not self.scene.blocks():
            QMessageBox.warning(self, "Экспорт PNG", "Холст пуст.")
            return
        bbox = self.scene.blocks()[0].sceneBoundingRect()
        for b in self.scene.blocks()[1:]:
            bbox = bbox.united(b.sceneBoundingRect())
        for a in self.scene.arrows():
            bbox = bbox.united(a.sceneBoundingRect())
        margin = 40
        bbox = bbox.adjusted(-margin, -margin, margin, margin)
        # Рендер в QImage
        from PySide6.QtCore import QSize
        size = QSize(int(bbox.width()), int(bbox.height()))
        image = QImage(size, QImage.Format_ARGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing, True)
        # Сдвинуть origin так, чтобы bbox начинался с (0, 0)
        from PySide6.QtGui import QTransform
        painter.setTransform(QTransform().translate(-bbox.x(), -bbox.y()))
        # Отрисовать сцену
        self.scene.render(painter, QRectF(bbox), bbox)
        painter.end()
        image.save(path)
        self.statusBar().showMessage(f"Сохранено PNG: {path}")

    def _save_json(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить схему", "scheme.json", "JSON (*.json)"
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.scene.to_json())
        self.statusBar().showMessage(f"Сохранено: {path}")

    def _load_json(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Загрузить схему", "", "JSON (*.json)"
        )
        if not path:
            return
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        center = self.view.viewport_center_scene()
        self.scene.set_placement_origin(QPointF(center.x(), center.y()))
        self.scene.clear_all()
        try:
            new_blocks, new_arrows = self.scene.load_fragment_from_text(text)
        except Exception as e:
            QMessageBox.warning(self, "Ошибка загрузки", str(e))
            return
        if new_blocks:
            bbox = new_blocks[0].sceneBoundingRect()
            for b in new_blocks[1:]:
                bbox = bbox.united(b.sceneBoundingRect())
            self.view.jump_to(bbox.center())
        self.statusBar().showMessage(f"Загружено: {path}")

    def _export_mermaid(self):
        blocks_data = [b.to_dict() for b in self.scene.blocks()]
        for i, b in enumerate(blocks_data):
            if "id" not in b:
                b["id"] = f"N{i}"
        block_index = {id(bb): i for i, bb in enumerate(self.scene.blocks())}
        arrows_data = []
        for a in self.scene.arrows():
            arrows_data.append({
                "startIndex": block_index.get(id(a.start_block), -1),
                "endIndex": block_index.get(id(a.end_block), -1),
                "label": a.label(),
            })
        text = to_mermaid(blocks_data, arrows_data)
        QGuiApplication.clipboard().setText(text)
        QMessageBox.information(
            self, "Mermaid",
            "Mermaid-код скопирован в буфер обмена:\n\n" + text[:500] + ("..." if len(text) > 500 else "")
        )

    def _ai_stub_dialog(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("AI-агент (stub)")
        dlg.resize(500, 360)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Опишите блок-схему текстом:"))
        edit = QPlainTextEdit()
        edit.setPlainText("Схема авторизации: ввод логина и пароля, проверка, пуск или ошибка.")
        lay.addWidget(edit)
        row = QHBoxLayout()
        btn_gen = QPushButton("Сгенерировать и вставить")
        btn_close = QPushButton("Закрыть")
        row.addWidget(btn_gen)
        row.addStretch(1)
        row.addWidget(btn_close)
        lay.addLayout(row)

        def gen():
            prompt = edit.toPlainText()
            try:
                result_text = get_agent().generate(prompt)
            except Exception as e:
                QMessageBox.warning(dlg, "AI ошибка", str(e))
                return
            self.input_dock.open_with_text(result_text)
            dlg.accept()

        btn_gen.clicked.connect(gen)
        btn_close.clicked.connect(dlg.accept)
        dlg.exec()

    def contextMenuEvent(self, event):
        scene_pt = self.view.mapToScene(self.view.mapFromGlobal(event.globalPos()))
        item = self.scene.itemAt(scene_pt, self.view.transform())
        if isinstance(item, ArrowItem):
            menu = QMenu(self)
            act_label = menu.addAction("Установить подпись…")
            act_yes = menu.addAction("Подпись: да")
            act_no = menu.addAction("Подпись: нет")
            act_clear = menu.addAction("Убрать подпись")
            menu.addSeparator()
            act_del = menu.addAction("Удалить стрелку")
            chosen = menu.exec(event.globalPos())
            if chosen is act_label:
                text, ok = QInputDialog.getText(self, "Подпись", "Текст подписи:", text=item.label())
                if ok:
                    item.set_label(text)
            elif chosen is act_yes:
                item.set_label("да")
            elif chosen is act_no:
                item.set_label("нет")
            elif chosen is act_clear:
                item.set_label("")
            elif chosen is act_del:
                self.scene.removeItem(item)
                self.scene.arrows().remove(item)
            event.accept()
            return
        if isinstance(item, BlockItem):
            menu = QMenu(self)
            submenu = menu.addMenu("Сменить тип")
            for t in ALL_BLOCK_TYPES:
                act = submenu.addAction(t)
                act.setData(t)
            menu.addSeparator()
            # Для условия — пункт «Настроить да/нет»
            if item.block_type == "Условие":
                act_cond = menu.addAction("Настроить да/нет…")
            else:
                act_cond = None
            menu.addSeparator()
            act_del = menu.addAction("Удалить блок")
            chosen = menu.exec(event.globalPos())
            if chosen is not None and chosen.data() is not None:
                item.set_type(chosen.data())
            elif chosen is act_cond:
                self._open_condition_editor(item)
            elif chosen is act_del:
                self.scene.remove_block(item)
            event.accept()
            return
        super().contextMenuEvent(event)

    def _open_condition_editor(self, block):
        """Мини-редактор условия: для каждой стороны выбрать «да»/«нет»/пусто.
        Включает живой мини-визуализатор блока с подписями по сторонам.
        """
        from PySide6.QtWidgets import (
            QDialog, QVBoxLayout, QFormLayout, QComboBox,
            QHBoxLayout, QPushButton, QLabel, QWidget,
        )
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QPainter, QPen, QBrush, QColor, QFont, QFontMetrics, QPolygonF

        dlg = QDialog(self)
        dlg.setWindowTitle("Настройка условия")
        dlg.resize(420, 320)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(f"Блок: «{block.text}»"))
        lay.addWidget(QLabel("Для каждой стороны — подпись выходящей стрелки:"))

        # Мини-визуализатор — рисует ромб с подписями по сторонам
        class ConditionPreview(QWidget):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.setMinimumSize(200, 160)
                self._labels = {0: "", 1: "", 2: "", 3: ""}

            def set_labels(self, labels):
                self._labels = dict(labels)
                self.update()

            def paintEvent(self, event):
                p = QPainter(self)
                p.setRenderHint(QPainter.Antialiasing, True)
                w, h = self.width(), self.height()
                cx, cy = w / 2, h / 2
                # Ромб 80x60
                rw, rh = 80, 60
                poly = QPolygonF([
                    (cx, cy - rh/2),
                    (cx + rw/2, cy),
                    (cx, cy + rh/2),
                    (cx - rw/2, cy),
                ])
                p.setBrush(QBrush(QColor("#ffffff")))
                p.setPen(QPen(QColor("#000000"), 2))
                p.drawPolygon(poly)
                # Текст блока
                p.setPen(QPen(QColor("#000000")))
                p.setFont(QFont("Helvetica", 10))
                fm = QFontMetrics(p.font())
                text = block.text if len(block.text) < 15 else block.text[:13] + "…"
                tw = fm.horizontalAdvance(text)
                p.drawText(int(cx - tw/2), int(cy + fm.ascent()/2), text)
                # Подписи по сторонам
                side_pos = {
                    0: (cx, cy - rh/2 - 12),       # сверху
                    1: (cx + rw/2 + 16, cy),        # справа
                    2: (cx, cy + rh/2 + 18),        # снизу
                    3: (cx - rw/2 - 16, cy),        # слева
                }
                p.setFont(QFont("Helvetica", 9))
                fm2 = QFontMetrics(p.font())
                for side, txt in self._labels.items():
                    if not txt:
                        continue
                    sx, sy = side_pos[side]
                    tw2 = fm2.horizontalAdvance(txt)
                    # Белый фон для читаемости
                    p.setBrush(QBrush(QColor(255, 255, 255, 220)))
                    p.setPen(Qt.NoPen)
                    p.drawRect(int(sx - tw2/2 - 2), int(sy - fm2.ascent()), tw2 + 4, fm2.height() + 2)
                    p.setPen(QPen(QColor("#000000")))
                    p.drawText(int(sx - tw2/2), int(sy), txt)

        preview = ConditionPreview()

        # Текущие labels по сторонам
        labels = {}
        for a in self.scene.arrows():
            if a.start_block is block:
                labels[a.start_side] = a.label()
        # Стороны по умолчанию: если есть стрелки с label — берем, иначе рекомендуем:
        # для условия — да снизу (2), нет справа (1) — если оба пустые
        if not labels:
            labels = {1: "нет", 2: "да"}
        preview.set_labels(labels)

        form = QFormLayout()
        side_names = {0: "Сверху", 1: "Справа", 2: "Снизу", 3: "Слева"}
        combos = {}
        for side_idx in (0, 1, 2, 3):
            cb = QComboBox()
            cb.addItem("(нет стрелки)", "")
            cb.addItem("да", "да")
            cb.addItem("нет", "нет")
            current = labels.get(side_idx, "")
            if current == "да":
                cb.setCurrentIndex(1)
            elif current == "нет":
                cb.setCurrentIndex(2)
            else:
                cb.setCurrentIndex(0)
            cb.currentIndexChanged.connect(lambda _, s=side_idx: self._on_combo_changed(combos, s, preview))
            combos[side_idx] = cb
            form.addRow(side_names[side_idx], cb)
        lay.addLayout(form)
        lay.addWidget(preview, 1)

        btn_row = QHBoxLayout()
        btn_apply = QPushButton("Применить")
        btn_apply.setDefault(True)
        btn_close = QPushButton("Закрыть")
        btn_row.addStretch(1)
        btn_row.addWidget(btn_apply)
        btn_row.addWidget(btn_close)
        lay.addLayout(btn_row)

        def apply():
            new_labels = {side: combos[side].currentData() for side in combos}
            for a in self.scene.arrows():
                if a.start_block is block:
                    a.set_label(new_labels.get(a.start_side, ""))
            block.update()
            dlg.accept()

        btn_apply.clicked.connect(apply)
        btn_close.clicked.connect(dlg.accept)
        dlg.exec()

    @staticmethod
    def _on_combo_changed(combos, side, preview):
        labels = {s: combos[s].currentData() for s in combos}
        preview.set_labels(labels)

    def closeEvent(self, event):
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("BlockDiagramDesktop")
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
