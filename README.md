# Enterprise AI Platform

Локальная AI-платформа для работы с документами, поиска информации и автоматизации задач с помощью AI-агентов. Поддерживает работу с языковыми моделями без использования облачных API.

[![CI](https://github.com/outeqa1/enterprise-ai-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/outeqa1/enterprise-ai-platform/actions/workflows/ci.yml) ![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white) ![React](https://img.shields.io/badge/React-TypeScript-149ECA?logo=react&logoColor=white) ![Ollama](https://img.shields.io/badge/LLM-Ollama-black) ![License MIT](https://img.shields.io/badge/License-MIT-blue)

[Быстрый старт](#быстрый-старт) · [Скриншоты](#скриншоты) · [Основные возможности](#основные-возможности) · [Демонстрация](#демонстрация) · [Документация](#документация) · [Ограничения](#ограничения) · [Лицензия](#лицензия)

## Быстрый старт

Для запуска на Windows понадобятся Git, Docker Desktop в режиме Linux-контейнеров и Ollama. Запустите Docker Desktop и Ollama, затем выполните в PowerShell одну команду:

```powershell
git clone https://github.com/outeqa1/enterprise-ai-platform.git; if ($LASTEXITCODE -ne 0) { throw 'Не удалось клонировать репозиторий.' }; Set-Location -LiteralPath .\enterprise-ai-platform -ErrorAction Stop; powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
```

При первой установке скрипт предложит скачать недостающие модели и скопировать токен для входа. Откройте [localhost:8080](http://localhost:8080), нажмите **Аккаунт** и вставьте токен. Для повторного входа возьмите его из поля `AGENT_USERS_JSON` в локальном файле `.env`.

| Действие | Команда из папки проекта |
| --- | --- |
| Запустить снова | `powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1` |
| Остановить сервисы | `powershell -NoProfile -ExecutionPolicy Bypass -File .\stop.ps1` |

## Скриншоты

<a href="docs/screenshots/workspace-ru.png"><img src="docs/screenshots/workspace-ru.png" width="75%" alt="Библиотека документов с загруженным демонабором Orion"></a>

<details>
<summary>Ответ с источниками и классификация документа</summary>

**Вопросы к документам.** Ответ модели и цитаты из демонабора Orion.

<a href="docs/screenshots/rag-ru.png"><img src="docs/screenshots/rag-ru.png" width="75%" alt="Ответ на вопрос с цитатами из документов"></a>

**Классификация.** Текст запроса и категория, выбранная моделью.

<a href="docs/screenshots/classification-ru.png"><img src="docs/screenshots/classification-ru.png" width="75%" alt="Результат классификации текста документа"></a>

</details>

## Основные возможности

- **RAG:** гибридный поиск по документам, Dense Retrieval, BM25, RRF, ответы со ссылками на источники.
- **LLM и ML:** локальная модель Qwen3, эмбеддинги, классификация документов.
- **AI-агенты:** LangGraph, Human-in-the-loop, MCP, A2A.
- **Рабочее пространство:** история диалогов, управление документами, светлая и тёмная темы.
- **Мониторинг:** Prometheus и Grafana.

## Демонстрация

В разделе **Документы** нажмите **Загрузить демо Orion** и дождитесь индексации. Откройте **Вопросы к документам** и спросите «Каков бюджет проекта Atlas?». Сверьте сумму в ответе с цитатами из проектных документов в блоке **Источники**.

## Документация

- [Установка и эксплуатация](docs/INSTALLATION.md)
- [Демонстрация и сценарии использования](docs/DEMO.md)
- [Архитектура и технологический стек](docs/ARCHITECTURE.md)
- [API и интеграции](docs/API.md)
- [Модели и локальный запуск](docs/MODELS.md)
- [Тестирование и результаты](docs/TESTING.md) · [Бенчмарки](docs/BENCHMARKS.md)
- [Безопасность](docs/SECURITY.md)
- [План развития](docs/ROADMAP.md)

## Ограничения

Проект предназначен для локального использования и не готов к промышленной эксплуатации. [Подробнее об ограничениях](docs/LIMITATIONS.md).

## Лицензия

[MIT](LICENSE).
