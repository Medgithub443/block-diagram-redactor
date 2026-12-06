"""AI-заглушка.

Это задел под будущую интеграцию с локальным агентом (llama-cpp-python).
Сейчас просто возвращает заранее заготовленный JSON с примером схемы.
Когда появится реальная модель — нужно будет реализовать LocalAgent
и переключить main.py на него.

Протокол простой:
  agent.generate(prompt: str) -> str  # возвращает JSON или Mermaid строкой
"""

from __future__ import annotations

import json
from typing import Protocol


class BlockGenerator(Protocol):
    def generate(self, prompt: str) -> str:
        """По текстовому описанию вернуть строку (JSON или Mermaid) с блок-схемой."""
        ...


class StubAgent:
    """Заглушка. Возвращает простую схему-пример для демонстрации пайплайна."""

    NAME = "stub"

    def generate(self, prompt: str) -> str:
        # Пытаемся понять, что хочет пользователь, по ключевым словам
        p = (prompt or "").lower()
        if "вход" in p or "login" in p or "авторизац" in p:
            schema = {
                "blocks": [
                    {"id":"a","type":"Начало / конец","x":0,"y":0,"text":"начало","width":120,"height":40},
                    {"id":"b","type":"Ввод / вывод","x":0,"y":90,"text":"ввести логин/пароль","width":120,"height":40},
                    {"id":"c","type":"Условие","x":0,"y":180,"text":"верный?","width":120,"height":40},
                    {"id":"d","type":"Блок","x":-160,"y":280,"text":"пустить в систему","width":120,"height":40},
                    {"id":"e","type":"Блок","x":160,"y":280,"text":"показать ошибку","width":120,"height":40},
                    {"id":"f","type":"Начало / конец","x":0,"y":380,"text":"конец","width":120,"height":40},
                ],
                "arrows": [
                    {"start_id":"a","end_id":"b","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
                    {"start_id":"b","end_id":"c","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
                    {"start_id":"c","end_id":"d","startConnectorIndex":3,"endConnectorIndex":0,"label":"да"},
                    {"start_id":"c","end_id":"e","startConnectorIndex":1,"endConnectorIndex":0,"label":"нет"},
                    {"start_id":"d","end_id":"f","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
                    {"start_id":"e","end_id":"f","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
                ],
            }
        else:
            # Универсальный пример
            schema = {
                "blocks": [
                    {"id":"a","type":"Начало / конец","x":0,"y":0,"text":"начало","width":120,"height":40},
                    {"id":"b","type":"Блок","x":0,"y":90,"text":"ввод данных","width":120,"height":40},
                    {"id":"c","type":"Условие","x":0,"y":180,"text":"данные корректны?","width":120,"height":40},
                    {"id":"d","type":"Блок","x":-160,"y":280,"text":"обработать","width":120,"height":40},
                    {"id":"e","type":"Блок","x":160,"y":280,"text":"повторить ввод","width":120,"height":40},
                    {"id":"f","type":"Начало / конец","x":0,"y":380,"text":"конец","width":120,"height":40},
                ],
                "arrows": [
                    {"start_id":"a","end_id":"b","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
                    {"start_id":"b","end_id":"c","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
                    {"start_id":"c","end_id":"d","startConnectorIndex":2,"endConnectorIndex":0,"label":"да"},
                    {"start_id":"c","end_id":"e","startConnectorIndex":1,"endConnectorIndex":0,"label":"нет"},
                    {"start_id":"d","end_id":"f","startConnectorIndex":2,"endConnectorIndex":0,"label":""},
                    {"start_id":"e","end_id":"b","startConnectorIndex":2,"endConnectorIndex":1,"label":""},
                ],
            }
        return json.dumps(schema, ensure_ascii=False, indent=2)


# Задел под будущую интеграцию:
# class LocalLlamaAgent:
#     def __init__(self, model_path: str):
#         from llama_cpp import Llama
#         self.llm = Llama(model_path=model_path, n_ctx=4096, verbose=False)
#     def generate(self, prompt: str) -> str:
#         system = (
#             "Ты генератор блок-схем. Верни JSON в формате "
#             '{blocks:[{id,type,text,x,y,width,height}], arrows:[{start_id,end_id,label,startConnectorIndex,endConnectorIndex}]}'
#         )
#         resp = self.llm.create_chat_completion(
#             messages=[{"role":"system","content":system},{"role":"user","content":prompt}],
#             temperature=0.2, max_tokens=2048, response_format={"type":"json_object"},
#         )
#         return resp["choices"][0]["message"]["content"]


# Текущая активная модель
_AGENT: BlockGenerator = StubAgent()

def get_agent() -> BlockGenerator:
    return _AGENT

def set_agent(agent: BlockGenerator):
    global _AGENT
    _AGENT = agent
