# TaskFlow

TaskFlow — настольное приложение для управления задачами и проектами. Интерфейс построен на PySide6, данные хранятся в PostgreSQL.

## Возможности

- Создание проектов, задач и меток.
- Просмотр задач списком или на Kanban-доске.
- Статусы, приоритеты, сроки, поиск, сортировка и фильтры.
- Импорт и экспорт задач в CSV.
- Создание PDF-отчётов по текущим фильтрам.
- Голосовой ввод названия и описания задачи.

## Требования

- Python 3.10 или новее.
- PostgreSQL и доступная база данных.
- Для голосового ввода нужны микрофон и подключение к интернету: распознавание выполняется через Google Speech Recognition.

## Установка и запуск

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
python -m pip install -r requirements.txt
python main.py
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
