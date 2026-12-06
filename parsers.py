"""Парсеры ввода: JSON (родной формат оригинала) и Mermaid (graph/flowchart).

parse_diagram_text(text) → (blocks_data: list[dict], arrows_data: list[dict])
Это ЕДИНСТВЕННАЯ точка входа для всего, что пользователь вставляет в спец-окно.
И AI, и вставка из буфера, и загрузка файла — все идут через неё.

Формат block dict (после парсинга):
  {x, y, text, width, height, type, fontSize, isBold, isItalic, textAlign,
   labelsPosition, id?}

Формат arrow dict:
  {startIndex?, endIndex?, start_id?, end_id?, startConnectorIndex,
   endConnectorIndex, nodes:[{x,y}], label}
"""

from __future__ import annotations

import json
import re
from typing import List, Tuple, Dict, Optional, Set, Tuple as PyTuple

# ----------------------------------------------------------------------
# Автоопределение: JSON или Mermaid
# ----------------------------------------------------------------------

def _looks_like_json(s: str) -> bool:
    s = s.strip()
    if not s:
        return False
    return s[0] in "{["

def parse_diagram_text(text: str) -> Tuple[List[dict], List[dict]]:
    """Определить формат и распарсить. Кидает ValueError с понятным сообщением."""
    text = (text or "").strip()
    if not text:
        return [], []
    if _looks_like_json(text):
        blocks, arrows = parse_json_diagram(text)
    else:
        blocks, arrows = parse_mermaid(text)
    return blocks, arrows


# ----------------------------------------------------------------------
# JSON: родной формат оригинала {blocks:[...], arrows:[...]}
# ----------------------------------------------------------------------

def parse_json_diagram(text: str) -> Tuple[List[dict], List[dict]]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"Невалидный JSON: {e.msg} (строка {e.lineno}, колонка {e.colno})")

    # Допустимы 2 формы: либо весь объект {blocks,arrows}, либо массив блоков
    if isinstance(data, list):
        blocks = data
        arrows = []
    elif isinstance(data, dict):
        blocks = data.get("blocks", [])
        arrows = data.get("arrows", [])
    else:
        raise ValueError("Ожидался JSON-объект {blocks,arrows} или массив блоков")

    if not isinstance(blocks, list):
        raise ValueError("'blocks' должен быть массивом")
    if not isinstance(arrows, list):
        raise ValueError("'arrows' должен быть массивом")

    # Валидация и нормализация
    norm_blocks = []
    for i, b in enumerate(blocks):
        if not isinstance(b, dict):
            raise ValueError(f"Блок #{i}: ожидался объект")
        if "type" not in b:
            b["type"] = "Блок"
        norm_blocks.append(b)

    norm_arrows = []
    for i, a in enumerate(arrows):
        if not isinstance(a, dict):
            raise ValueError(f"Стрелка #{i}: ожидался объект")
        norm_arrows.append(a)

    return norm_blocks, norm_arrows


# ----------------------------------------------------------------------
# Mermaid: graph TD/LR ... A[Процесс] --> B{Условие}; B -->|да| C
# ----------------------------------------------------------------------

# Формы узлов в Mermaid. Каждая форма — (regex, key). Порядок важен:
# более длинные/специфичные формы идут ПЕРВЫМИ, чтобы не «съедались»
# более короткими (например, [[x]] должно матчиться раньше [x]).
SHAPE_PATTERNS: List[PyTuple[str, str]] = [
    (r"\[\[(.+?)\]\]",          "subroutine"),   # [[text]]   -> Подпрограмма
    (r"\(\((.+?)\)\)",          "terminal"),     # ((text))   -> Начало/конец (двойные скобки)
    (r"\(\[(.+?)\]\)",          "stadium"),      # ([text])   -> stadium с квадратными (особая форма Mermaid)
    (r"\(\{(.+?)\}\)",          "stadium"),      # ({text})   -> stadium с фигурными (Mermaid extension)
    (r"\[/\\(.+?)\\\/\]",       "io_input"),     # [/text\]   -> input alt
    (r"\[/(.+?)/\]",            "io_input"),     # [/text/]   -> ввод
    (r"\[\\(.+?)\\/\]",         "io_output"),    # [\text\]   -> вывод
    (r"\[(.+?)/\]",             "io_output"),    # [text/]    -> вывод
    (r"\\\((.+?)\\\)",          "display"),      # \((text)\)
    (r"\((.+?)\)",              "stadium"),      # (text)     -> stadium (oval)
    (r"\{(.+?)\}",              "decision"),     # {text}     -> ромб (условие)
    (r">\((.+?)\)",             "asymmetric"),   # >(text)
    (r"\[(.+?)\]",              "process"),      # [text]     -> прямоугольник
    (r">(.+?)\]",               "asymmetric"),   # >text]
    (r">>(.+?)<<",              "label"),        # >>text<<
]

# Полный паттерн формы — используется в split-режиме
_FULL_SHAPE_PATTERN = "|".join(f"(?:{p[0]})" for p in SHAPE_PATTERNS)

# Узел: ID + опциональная форма
_NODE_RE = re.compile(
    r"^\s*([A-Za-z0-9_]+)\s*"
    r"((?:" + "|".join(p[0] for p in SHAPE_PATTERNS) + r"))?"
    r"\s*(?:\"([^\"]*)\")?\s*$"
)

# Символ стрелки с опц. подписью. Делим по нему.
# Виды: -->, ---, ==>, ===, -.->, --.->, ~> , ->, => , -, --, ====
# Mermaid допускает много вариантов, мы ловим основные.
_ARROW_SPLIT = re.compile(
    r"\s*"                                              # пробелы до
    r"(?P<arrow>-\.->|-\.\.->|==>|===>|---|--->|-->|->|-\.>|~~~>|~~>|~>|<--|<==|<-)"  # символ
    r"\s*(?:\|(?P<label>[^|]+)\|)?"                     # опц. подпись
    r"\s*"                                              # пробелы после
)


def parse_mermaid(text: str) -> Tuple[List[dict], List[dict]]:
    """Парсит Mermaid flowchart/graph синтаксис.

    Перед парсингом нормализует альтернативные синтаксисы:
      A -- Label --> B    →  A -->|Label| B
      A --- Label --- B   →  A ---|Label| B  (просто игнорируем, convert to -->)
      A -. Label .-> B    →  A -.->|Label| B
    """
    # Нормализация: «A -- текст --> B» → «A -->|текст| B»
    # Делаем это регексом построчно — преобразуем --текст--> и -- текст -->
    text = _normalize_mermaid_syntax(text)

    lines = text.splitlines()
    direction = "TD"  # по умолчанию
    nodes: Dict[str, dict] = {}      # id -> node dict
    edges: List[dict] = []
    node_order: List[str] = []

    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        if s.startswith("%%"):
            continue
        # Директива graph/flowchart
        m = re.match(r"^(?:graph|flowchart)\s+(TD|LR|RL|BT|TB)\b", s, re.IGNORECASE)
        if m:
            direction = m.group(1).upper()
            if direction == "TB":
                direction = "TD"
            continue
        # Пропускаем служебные строки
        if re.match(r"^(graph|flowchart)\s*$", s, re.IGNORECASE):
            continue
        if s.startswith("subgraph") or s.startswith("end") or s.startswith("style") \
           or s.startswith("classDef") or s.startswith("class") or s.startswith("click"):
            continue

        # Несколько операторов на строке через ;
        for stmt in s.split(";"):
            stmt = stmt.strip()
            if not stmt:
                continue
            _parse_mermaid_stmt(stmt, nodes, edges, node_order)

    # Если после парсинга узлы без позиции — вычисляем простую топологическую
    # раскладку в направлении direction.
    _layout_mermaid(nodes, node_order, edges, direction)

    blocks = list(nodes.values())
    return blocks, edges


def _normalize_mermaid_syntax(text: str) -> str:
    """Преобразовать альтернативные синтаксисы Mermaid в канонический.

    Поддерживаемые преобразования:
      A -- Label --> B    →  A -->|Label| B
      A -. Label .-> B    →  A -.->|Label| B
      A == Label ==> B    →  A ==>|Label| B
    """
    out_lines = []
    for line in text.splitlines():
        s = line
        # «A -- Label --> B» → «A -->|Label| B»
        # Регекс: ID, потом -- текст (не содержащий -->), потом -->, потом ID
        # Делаем в цикле, т.к. на строке может быть несколько таких
        pattern = r"([A-Za-z0-9_]+)\s*--\s+([^->\n|]+?)\s+-->\s*([A-Za-z0-9_]+)"
        while True:
            new_s, n = re.subn(pattern, r"\1 -->|\2| \3", s)
            if n == 0:
                break
            s = new_s
        # «A -. Label .-> B» → «A -.->|Label| B»
        pattern2 = r"([A-Za-z0-9_]+)\s*-\.\s+([^->\n|]+?)\s+\.->\s*([A-Za-z0-9_]+)"
        while True:
            new_s, n = re.subn(pattern2, r"\1 -.->|\2| \3", s)
            if n == 0:
                break
            s = new_s
        # «A == Label ==> B» → «A ==>|Label| B»
        pattern3 = r"([A-Za-z0-9_]+)\s*==\s+([^=>\n|]+?)\s+==>\s*([A-Za-z0-9_]+)"
        while True:
            new_s, n = re.subn(pattern3, r"\1 ==>|\2| \3", s)
            if n == 0:
                break
            s = new_s
        out_lines.append(s)
    return "\n".join(out_lines)


def _parse_mermaid_stmt(stmt: str, nodes: Dict[str, dict], edges: List[dict],
                        node_order: List[str]):
    """Разобрать один оператор Mermaid.

    Стратегия: ищем символ стрелки _ARROW_SPLIT. Если есть — это edge,
    разбираем левую и правую часть как «узел с опц. формой».
    Если нет — пробуем как объявление узла.
    """
    # Уберём ведущие/завершающие пробелы
    s = stmt.strip()
    if not s:
        return

    # Сначала — попытка разобрать как edge (через split)
    m_arrow = _ARROW_SPLIT.search(s)
    if m_arrow:
        left_part = s[:m_arrow.start()].strip()
        right_part = s[m_arrow.end():].strip()
        if not left_part or not right_part:
            return
        # Левая часть: «id<shape>» или «id»
        left_node = _parse_node_token(left_part)
        right_node = _parse_node_token(right_part)
        if left_node and right_node:
            # Зарегистрировать/обновить узлы
            _register_node(left_node, nodes, node_order)
            _register_node(right_node, nodes, node_order)
            edges.append({
                "start_id": left_node["id"],
                "end_id": right_node["id"],
                "label": (m_arrow.group("label") or "").strip(),
                "startConnectorIndex": None,
                "endConnectorIndex": None,
                "nodes": [],
                "startIndex": None,
                "endIndex": None,
            })
            return

    # Объявление узла: «id<shape>»
    node = _parse_node_token(s)
    if node:
        _register_node(node, nodes, node_order)
        return

    # Не распознали — тихо игнорируем (subgraph style и т.п.)


def _parse_node_token(token: str):
    """Разобрать 'A[text]' / 'A{text}' / 'A((text))' / 'A'.

    Возвращает dict с ключами: id, raw_shape (regex-строка или None),
    inner_text (внутри формы, или None), text (итоговый текст — inner или id),
    type_key (ключ формы или 'process').
    """
    m = _NODE_RE.match(token)
    if not m:
        return None
    nid = m.group(1)
    shape_text = m.group(2)  # вся форма или None
    quoted = m.group(3)     # подпись в кавычках или None

    if shape_text:
        inner, type_key = _extract_shape(shape_text)
        text = quoted if quoted else inner
    else:
        inner, type_key = None, "process"
        text = quoted if quoted else nid

    return {
        "id": nid,
        "raw_shape": shape_text,
        "inner_text": inner,
        "text": text,
        "type_key": type_key,
    }


def _register_node(node_token: dict, nodes: Dict[str, dict], node_order: List[str]):
    nid = node_token["id"]
    if nid in nodes:
        # Обновить type/text если в этом токене есть форма
        if node_token["raw_shape"]:
            nodes[nid]["type"] = _mermaid_type_to_block(node_token["type_key"])
            nodes[nid]["text"] = node_token["text"]
    else:
        nodes[nid] = _make_block(
            nid, _mermaid_type_to_block(node_token["type_key"]),
            node_token["text"],
        )
        node_order.append(nid)


def _maybe_update_shape(stmt: str, nid: str, nodes: Dict[str, dict]):
    """Не используется в новой схеме — оставлено для совместимости."""
    pass


def _extract_shape(shape_text: str) -> Tuple[str, str]:
    """Вернуть (внутренний текст, ключ типа)."""
    for pat, type_key in SHAPE_PATTERNS:
        m = re.match(pat, shape_text)
        if m:
            return m.group(1), type_key
    return shape_text, "process"


def _mermaid_type_to_block(key: str) -> str:
    from theme import (
        BLOCK_TYPE, CONDITION_TYPE, BEGIN_END_TYPE, PROCEDURE_TYPE,
        IN_OUT_TYPE, DISPLAY_TYPE, LABEL_TYPE, TEXT_TYPE,
    )
    return {
        "process":      BLOCK_TYPE,
        "decision":     CONDITION_TYPE,
        "terminal":     BEGIN_END_TYPE,
        "stadium":      BEGIN_END_TYPE,
        "subroutine":   PROCEDURE_TYPE,
        "io_input":     IN_OUT_TYPE,
        "io_output":    IN_OUT_TYPE,
        "io_input_alt": DISPLAY_TYPE,
        "asymmetric":   BLOCK_TYPE,
        "label":        LABEL_TYPE,
    }.get(key, BLOCK_TYPE)


def _make_block(node_id: str, type_str: str, text: str) -> dict:
    from theme import DEFAULT_SIZES
    w, h = DEFAULT_SIZES.get(type_str, (120, 40))
    return {
        "id": node_id,
        "x": 0, "y": 0,
        "text": text or node_id,
        "width": w, "height": h,
        "type": type_str,
        "fontSize": 14,
        "isBold": False, "isItalic": False,
        "textAlign": "center",
        "labelsPosition": 1,
    }


# ----------------------------------------------------------------------
# Простая топологическая раскладка Mermaid
# ----------------------------------------------------------------------

def _layout_mermaid(nodes: Dict[str, dict], node_order: List[str],
                    edges: List[dict], direction: str):
    """Полная раскладка Mermaid по алгоритму:

    Шаг 1. (Уже выполнен ранее) — парсинг узлов и связей.
    Шаг 2. Ранжирование: BFS от корней (узлы без входящих рёбер).
           Циклы — игнорируем стрелку снизу-вверх при расчёте уровня
           (узел остаётся на максимальном уровне, чтобы не зациклиться).
    Шаг 3. Минимизация пересечений внутри уровня: узлы сортируются
           по средней X-координате их родителей.
    Шаг 4. Координаты:
           Y = уровень * (высота_блока + vgap)
           X — ряд центрируется. Корректировка: 1 потомок — под центром
           родителя, 2 — симметрично влево/вправо.
    """
    if not nodes:
        return

    # --- Шаг 2: Ранжирование (BFS от корней) ---------------------------
    incoming: Dict[str, int] = {nid: 0 for nid in nodes}
    children: Dict[str, List[str]] = {nid: [] for nid in nodes}
    parents: Dict[str, List[str]] = {nid: [] for nid in nodes}
    for e in edges:
        s, t = e["start_id"], e["end_id"]
        if s in nodes and t in nodes:
            incoming[t] += 1
            children[s].append(t)
            parents[t].append(s)

    roots = [n for n in node_order if incoming[n] == 0]
    if not roots:
        # Циклический граф — берём первый узел как корень
        roots = [node_order[0]]

    levels: Dict[str, int] = {}
    # Longest-path layering: узел на уровень max(родители) + 1
    # Это даёт «начало сверху, каждый следующий ниже».
    queue = [(r, 0) for r in roots]
    for r in roots:
        levels[r] = 0
    changed = True
    while changed:
        changed = False
        for nid in nodes:
            if not parents[nid]:
                levels[nid] = 0
                continue
            parent_levels = [levels.get(p, 0) for p in parents[nid]]
            new_lvl = max(parent_levels) + 1
            if levels.get(nid, -1) != new_lvl:
                levels[nid] = new_lvl
                changed = True

    # Узлы без уровня — на 0
    for nid in nodes:
        if nid not in levels:
            levels[nid] = 0

    max_lvl = max(levels.values()) if levels else 0

    # --- Шаг 3: Сортировка внутри уровней (минимизация пересечений) -----
    by_level: Dict[int, List[str]] = {}
    for nid, lvl in levels.items():
        by_level.setdefault(lvl, []).append(nid)

    # X-координаты для родителей (top-down проход)
    # Уровень 0 — корни. Раскладываем их в строку.
    # Уровень N+1 — узлы сортируются по средней X родителя.
    x_of: Dict[str, float] = {}
    dx_step = 160   # горизонтальный шаг между блоками
    dy_step = 100   # вертикальный шаг между уровнями
    # Сначала раскладываем корни (уровень 0)
    roots_sorted = by_level.get(0, [])
    for i, nid in enumerate(roots_sorted):
        x_of[nid] = i * dx_step
    # Для остальных уровней — по средней X родителя
    for lvl in range(1, max_lvl + 1):
        nids = by_level.get(lvl, [])
        # Для каждого узла — средняя X его родителей
        nid_avg_x = []
        for nid in nids:
            if parents[nid]:
                avg = sum(x_of.get(p, 0) for p in parents[nid]) / len(parents[nid])
            else:
                avg = 0
            nid_avg_x.append((nid, avg))
        # Сортируем по средней X
        nid_avg_x.sort(key=lambda t: t[1])
        # Раскладываем в строку с шагом dx_step, начиная с минимальной X
        if nid_avg_x:
            min_x = min(avg for _, avg in nid_avg_x)
            for i, (nid, avg) in enumerate(nid_avg_x):
                x_of[nid] = min_x + i * dx_step

    # --- Шаг 4: Корректировка X по родителям ---------------------------
    # 1 потомок — строго под центром родителя
    # 2 потомка — симметрично влево/вправо от центра родителя
    for lvl in range(0, max_lvl + 1):
        nids = by_level.get(lvl, [])
        for nid in nids:
            kids = children[nid]
            if len(kids) == 1:
                k = kids[0]
                if levels.get(k, 0) > lvl:
                    x_of[k] = x_of.get(nid, 0)
            elif len(kids) == 2:
                k1, k2 = kids
                px = x_of.get(nid, 0)
                if levels.get(k1, 0) > lvl and levels.get(k2, 0) > lvl:
                    x_of[k1] = px - dx_step / 2
                    x_of[k2] = px + dx_step / 2

    # --- Центрируем ряд по горизонтали ---------------------------------
    # Найдём общий bbox X и сдвинем к нулю (центр = 0)
    if x_of:
        min_x = min(x_of.values())
        max_x = max(x_of.values())
        cx = (min_x + max_x) / 2
        for nid in x_of:
            x_of[nid] -= cx

    # --- Финальные координаты ------------------------------------------
    from theme import GRID_SIZE
    for nid in nodes:
        if direction in ("TD", "BT"):
            x = x_of.get(nid, 0)
            y = levels.get(nid, 0) * dy_step
            if direction == "BT":
                y = -y  # снизу вверх
        else:  # LR / RL
            x = levels.get(nid, 0) * dx_step
            y = x_of.get(nid, 0)
            if direction == "RL":
                x = -x
        # Snap к сетке
        snap = lambda v: ((int(v) + GRID_SIZE // 2) // GRID_SIZE) * GRID_SIZE
        nodes[nid]["x"] = snap(x)
        nodes[nid]["y"] = snap(y)

    # --- Стороны коннекторов -------------------------------------------
    for e in edges:
        s, t = e["start_id"], e["end_id"]
        if s not in nodes or t not in nodes:
            continue
        sx, sy = nodes[s]["x"], nodes[s]["y"]
        tx, ty = nodes[t]["x"], nodes[t]["y"]
        if direction in ("TD", "BT"):
            # Вертикальный layout: стрелка идёт сверху вниз
            # Но если цель выше — инвертируем
            if ty > sy:
                e["startConnectorIndex"] = 2  # bottom
                e["endConnectorIndex"] = 0    # top
            else:
                e["startConnectorIndex"] = 0  # top
                e["endConnectorIndex"] = 2    # bottom
        else:  # LR / RL
            if tx > sx:
                e["startConnectorIndex"] = 1  # right
                e["endConnectorIndex"] = 3    # left
            else:
                e["startConnectorIndex"] = 3  # left
                e["endConnectorIndex"] = 1    # right


# ----------------------------------------------------------------------
# Экспорт обратно в Mermaid (для интеропа)
# ----------------------------------------------------------------------

def to_mermaid(blocks: List[dict], arrows: List[dict]) -> str:
    """Сериализует список блоков/стрелок в mermaid flowchart TD."""
    id_map = {}
    for i, b in enumerate(blocks):
        bid = b.get("id") or f"N{i}"
        id_map[i] = bid

    lines = ["flowchart TD"]
    for i, b in enumerate(blocks):
        bid = id_map[i]
        text = b.get("text", "")
        t = b.get("type", "Блок")
        from theme import (
            BLOCK_TYPE, CONDITION_TYPE, BEGIN_END_TYPE, PROCEDURE_TYPE,
            IN_OUT_TYPE, DISPLAY_TYPE, LABEL_TYPE,
        )
        if t == CONDITION_TYPE:
            shape = f"{{{text}}}"
        elif t == BEGIN_END_TYPE:
            shape = f"([{text}])"   # stadium с квадратными — каноничная форма Mermaid
        elif t == PROCEDURE_TYPE:
            shape = f"[[{text}]]"
        elif t == IN_OUT_TYPE:
            shape = f"[/{text}/]"
        elif t == LABEL_TYPE:
            shape = f"(({text}))"
        else:
            shape = f"[{text}]"
        lines.append(f"    {bid}{shape}")

    for a in arrows:
        si = a.get("startIndex", -1) if a.get("startIndex") is not None else -1
        ei = a.get("endIndex", -1) if a.get("endIndex") is not None else -1
        # Для mermaid-источника startIndex/endIndex могут быть None,
        # но есть start_id/end_id — пробуем по ним
        if si < 0 and a.get("start_id") and a.get("start_id") in id_map.values():
            si = next(i for i, v in id_map.items() if v == a["start_id"])
        if ei < 0 and a.get("end_id") and a.get("end_id") in id_map.values():
            ei = next(i for i, v in id_map.items() if v == a["end_id"])
        if si < 0 or ei < 0:
            continue
        s = id_map.get(si, "?")
        t = id_map.get(ei, "?")
        lbl = a.get("label", "")
        if lbl:
            lines.append(f"    {s} -->|{lbl}| {t}")
        else:
            lines.append(f"    {s} --> {t}")
    return "\n".join(lines)
