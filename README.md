# Enterprise AI Platform

Учебный проект для работы с документами и будущей RAG-системой. Сейчас реализованы FastAPI и асинхронный CRUD текстовых документов в PostgreSQL. План развития — в [ROADMAP.md](ROADMAP.md).

## Установка в Windows и PowerShell

Нужны Python 3.12, Git и запущенный Docker Desktop с Linux containers. В терминале VS Code откройте корень проекта и выполните:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Команды создают изолированное виртуальное окружение, устанавливают зависимости и копируют пример локальных настроек. Если `py` недоступен, используйте полный путь к Python 3.12: `& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m venv .venv`. В VS Code выберите `.venv\Scripts\python.exe` через **Python: Select Interpreter**. Прямой путь к Python не требует активации окружения.

В `.env` указан только учебный пароль. Для своей установки измените `POSTGRES_PASSWORD` и пароль в `DATABASE_URL` согласованно; специальные символы в URL нужно кодировать. `.env` не включается в Git. Параметры PostgreSQL используются при первом создании тома; изменение переменных само по себе не меняет пользователя и пароль уже существующей базы.

```powershell
docker compose up -d --wait
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Первая команда запускает PostgreSQL и ждёт готовности, вторая применяет миграции к базе из `DATABASE_URL`. Данные хранятся в именованном Docker-томе. Приложение запускается на Windows и подключается к порту `127.0.0.1:5432`; при изменении `POSTGRES_PORT` измените порт и в `DATABASE_URL`.

## Запуск API

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Команда запускает сервер разработки. Swagger UI: http://127.0.0.1:8000/docs. `GET /health` проверяет ответ приложения, а не соединение с базой. Остановить сервер можно через `Ctrl+C`.

В Swagger доступны `POST /documents`, `GET /documents`, `GET /documents/{id}`, `PUT /documents/{id}` и `DELETE /documents/{id}`. Для создания передайте, например, `{"title":"Пример","content":"Текст документа","source":"manual"}`; `source` необязателен. `PUT` заменяет поля документа целиком. Список поддерживает `offset` и `limit` (до 100). ID — UUID, отсутствующий документ возвращает 404, ошибки валидации — 422. Пока API не имеет аутентификации и предназначен для локального обучения.

## Тесты

После запуска PostgreSQL и применения миграции в том же PowerShell:

```powershell
$env:TEST_DATABASE_URL = (Get-Content .env | Where-Object { $_ -like 'DATABASE_URL=*' }) -replace '^DATABASE_URL=', ''
.\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:TEST_DATABASE_URL
```

Первая команда задаёт адрес тестовой базы в текущем терминале; вторая запускает тесты, последняя удаляет переменную из текущего процесса PowerShell. Интеграционные тесты проверяют CRUD на PostgreSQL в транзакции с откатом. Используйте отдельную тестовую базу при работе с ценными данными. Без `TEST_DATABASE_URL` интеграционные тесты пропускаются, а не считаются проверкой базы.

```powershell
docker compose stop
```

Эта команда останавливает PostgreSQL, сохраняя контейнер и том. Для повторного запуска используйте `docker compose up -d --wait`.

## Устройство

- `app/config.py` читает настройки через Pydantic Settings; `app/database.py` создаёт асинхронный engine и сессии.
- `app/models.py` описывает таблицу SQLAlchemy; `app/schemas.py` — входные и выходные схемы Pydantic.
- `app/repository.py` выполняет запросы и фиксирует транзакции; `app/routes.py` преобразует HTTP-запросы в вызовы репозитория; `app/main.py` собирает приложение.
- `migrations/` содержит настройки Alembic и историю изменений схемы; `compose.yaml` описывает PostgreSQL.
- `tests/` содержит тесты состояния и интеграционные проверки API.

## Учебная классификация документов

В `data/corporate_documents.csv` находится 48 искусственных текстов категорий `finance`, `hr` и `it`. Pandas очищает пустые значения и пробелы; TF-IDF приводит текст к нижнему регистру, извлекает слова и пары слов и создаёт матрицу признаков. Данные разделяются стратифицированно с фиксированным seed: 75% для обучения и 25% для оценки. Logistic Regression и Gradient Boosting сравниваются по accuracy и macro precision, recall и F1. TF-IDF обучается отдельно внутри каждого конвейера только на обучающей выборке.

```powershell
.\.venv\Scripts\python.exe -m app.ml.training
```

Команда выводит метрики и сохраняет обученную логистическую регрессию вместе с TF-IDF в `artifacts/document_classifier.joblib`. Модель выбрана заранее; результаты тестовой выборки не используются для её выбора. Небольшой синтетический набор не позволяет судить о качестве на реальных документах. Для настоящей оценки нужны независимые данные, проверка качества разметки и отдельная валидационная выборка.

После обучения и запуска API отправьте в `POST /classification` JSON `{"text":"Заявление на отпуск сотрудника"}`. Ответ содержит `label`; без файла модели возвращается 503. Путь можно задать через переменную `MODEL_PATH`. Загружайте только модели из доверенного источника: формат joblib допускает выполнение кода при загрузке. Артефакты исключены из Git и должны создаваться локально. Перед обновлением scikit-learn модель следует переобучить.

```powershell
.\.venv\Scripts\python.exe -m jupyter lab
```

Команда запускает JupyterLab. Откройте `notebooks/ml_basics.ipynb`, выберите ядро виртуального окружения и выполняйте ячейки последовательно; ноутбук объясняет статистику, матрицу TF-IDF, линейную модель и метрики. При выполнении ячеек рабочим каталогом должна быть папка `notebooks`.

## Deep Learning и NLP

Для запуска текущего API дополнительно необходимы зависимости из `requirements-deep.txt`. Сначала установите подходящую сборку PyTorch в существующее `.venv`. Например, для NVIDIA GPU с совместимым драйвером используется CUDA-сборка (загрузка около 2,5 ГБ):

```powershell
.\.venv\Scripts\python.exe -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cu124
.\.venv\Scripts\python.exe -m pip install -r requirements-deep.txt
```

Для CPU вместо первой команды используйте индекс `https://download.pytorch.org/whl/cpu`; затем выполните вторую команду. На другом оборудовании выберите подходящую сборку по [инструкциям PyTorch](https://pytorch.org/get-started/locally/). Код выбирает CUDA при доступности и иначе CPU. Проверить выбор можно командой `.\.venv\Scripts\python.exe -c "import torch; print(torch.cuda.is_available())"`.

Сначала согласуйте загрузку весов: файл модели занимает около 471 МБ, также загружаются файлы токенизатора. Команда ниже явно загружает закреплённую ревизию только в локальную папку `models/`; API не скачивает веса автоматически.

```powershell
.\.venv\Scripts\python.exe -m app.nlp.download
```

Используется [paraphrase-multilingual-MiniLM-L12-v2](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2): автор указывает русский и английский, но казахский не включён в список языков карточки. Токенизатор принимает казахский текст, однако качество на казахском необходимо отдельно оценить и пока оно не гарантировано. Тексты обрезаются до 128 токенов; padding исключается из усреднения с помощью attention mask. Контекстные векторы токенов усредняются и нормализуются в вектор документа; cosine similarity сравнивает направления векторов.

```powershell
.\.venv\Scripts\python.exe -m app.nlp.training
```

Команда вычисляет эмбеддинги, обучает небольшую нейросеть на замороженных признаках и сравнивает её с двумя классическими моделями на том же разбиении. Сохраняются локальные артефакты в `artifacts/`. Transformer не дообучается; этот учебный синтетический набор не годится для вывода о промышленном качестве или сопоставления языков.

В Swagger доступны `POST /nlp/embeddings` с `{"text":"..."}`, `POST /nlp/similarity` с полями `text_a` и `text_b`, а после обучения — `POST /nlp/classify` с полем `text`. При отсутствии локальных файлов API возвращает 503. Ноутбук `notebooks/deep_nlp.ipynb` показывает токены, маски, векторы и сравнение моделей; запускайте его из каталога `notebooks`.
