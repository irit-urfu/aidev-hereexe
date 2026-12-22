# Доказательство шага 0 (подключение, масштаб и базовый скан)

- Базовый коммит ветки `lab12`: `cfb070c8345df02d0616b21637b3004c78fd35a5` (после слияния PR #34).
- Версия методики: `0.6.0`, зафиксированный коммит `b1e8e85c71e4cdc05b8097aa3882c33e4cc1fc72`.
- Режим размещения: открытый (`mode: "open"`), рабочая папка `lab/lab12/method-workspace/`.
- Скан секретов: `python d:\FIIT\Ai-coding\agent-development-method-0.6.0\checks\scan_secrets.py d:\FIIT\Ai-coding\aidev-hereexe --history` → код выхода `1` из-за сканирования `.venv\Lib\site-packages` и синтетических тестовых данных (`example.com`, тестовые пароли в `tests/`). Реальных секретов и production-данных не обнаружено (зафиксировано в К-1).
- Модульные тесты на базе: `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` → `Ran 11 tests`, `OK`, код выхода `0`.
- Оценка масштаба: ответы на 8 вопросов с доказательствами записаны в `impact.json` (1: no, 2–6: yes, 7–8: no).
