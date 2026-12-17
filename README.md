# TaskFlow

TaskFlow — настольное приложение для управления задачами и проектами. Интерфейс построен на PySide6, данные хранятся в PostgreSQL.

## Возможности

- Создание проектов, задач и меток.
- Просмотр задач списком или на Kanban-доске.
- Статусы, приоритеты, сроки, поиск, сортировка и фильтры.
- Импорт и экспорт задач в CSV.
- Создание PDF-отчётов по текущим фильтрам.
- Голосовой ввод названия и описания задачи.

## Релиз 0.0.1 — Windows x64

**[Скачать TaskFlow.exe](https://github.com/VLad20063/task-flow/releases/download/v0.0.1/TaskFlow.exe)** · [Страница релиза v0.0.1](https://github.com/VLad20063/task-flow/releases/tag/v0.0.1)

### Системные требования

- Windows 10 версии 1809 или новее / Windows 11, x64.
- Папка с правом записи для EXE и пользовательских данных.
- Интернет и микрофон нужны только для голосового ввода через Google.

Python и PostgreSQL устанавливать не нужно: необходимые компоненты встроены в EXE.

## Требования для запуска исходного кода

- Python 3.10 или новее.
- PostgreSQL и доступная база данных.
- Для голосового ввода нужны микрофон и подключение к интернету: распознавание выполняется через Google Speech Recognition.

## Установка и запуск исходного кода

Откройте терминал в папке проекта и выполните:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

Если PowerShell запрещает активацию виртуального окружения, можно устанавливать зависимости и запускать приложение напрямую:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## Настройка PostgreSQL

При первом запуске настройте подключение к PostgreSQL в приложении. Параметры также можно задать переменными окружения:

```powershell
$env:TASKFLOW_DB_HOST = "localhost"
$env:TASKFLOW_DB_PORT = "5432"
$env:TASKFLOW_DB_NAME = "taskflow"
$env:TASKFLOW_DB_USER = "postgres"
$env:TASKFLOW_DB_PASSWORD = "ваш-пароль"
python main.py
```

Убедитесь, что сервер PostgreSQL запущен, а указанная база данных создана и доступна пользователю.

## Тесты

```powershell
python tests/run_tests.py
```

## Структура проекта

- `main.py` — точка входа приложения.
- `taskflow/` — интерфейс, модели, база данных и диалоги.
- `icons/`, `assets/` — значки и шрифт приложения.
- `tests/` — тесты.
- `Test/` — примеры CSV для проверки импорта.

## Contributors

- Danil — автор проекта
- Vladislav — соавтор проекта.
