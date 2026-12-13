"""PostgreSQL storage for projects, tasks, tags, and workspace profile."""

from __future__ import annotations

import json
import logging
import os
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from functools import wraps
from pathlib import Path
from typing import Iterator

import psycopg
from psycopg import sql

from .models import PRIORITIES, STATUSES, Task

logger = logging.getLogger("taskflow.database")


def _logged_operation(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        logger.info("Операция БД начата: %s", function.__name__)
        try:
            result = function(*args, **kwargs)
        except Exception:
            logger.exception("Ошибка операции БД: %s", function.__name__)
            raise
        logger.info("Операция БД выполнена: %s", function.__name__)
        return result
    return wrapped


@dataclass
class DatabaseSettings:
    host: str = "localhost"
    port: int = 5432
    dbname: str = "taskflow"
    user: str = "postgres"
    password: str = ""


def settings_path() -> Path:
    base = Path(os.getenv("APPDATA", Path.home() / ".config")) / "TaskFlow"
    base.mkdir(parents=True, exist_ok=True)
    return base / "postgres.json"


def load_settings() -> DatabaseSettings:
    path = settings_path()
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        values = {}
    for key, env_name in (("host", "TASKFLOW_DB_HOST"), ("port", "TASKFLOW_DB_PORT"),
                          ("dbname", "TASKFLOW_DB_NAME"), ("user", "TASKFLOW_DB_USER"),
                          ("password", "TASKFLOW_DB_PASSWORD")):
        if os.getenv(env_name) is not None:
            values[key] = os.getenv(env_name)
    return DatabaseSettings(host=values.get("host", "localhost"), port=int(values.get("port", 5432)),
                            dbname=values.get("dbname", "taskflow"), user=values.get("user", "postgres"),
                            password=values.get("password", ""))


def save_settings(settings: DatabaseSettings) -> None:
    settings_path().write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Сохранены параметры подключения PostgreSQL (сервер=%s, порт=%s, база=%s, пользователь=%s)",
                settings.host, settings.port, settings.dbname, settings.user)


def _connect(dbname: str | None = None) -> psycopg.Connection:
    settings = load_settings()
    return psycopg.connect(host=settings.host, port=settings.port, dbname=dbname or settings.dbname,
                           user=settings.user, password=settings.password, connect_timeout=5)


@contextmanager
def connect() -> Iterator[psycopg.Connection]:
    settings = load_settings()
    try:
        with _connect() as conn:
            logger.info("Соединение с PostgreSQL установлено (сервер=%s, порт=%s, база=%s, пользователь=%s)",
                        settings.host, settings.port, settings.dbname, settings.user)
            try:
                yield conn
            except Exception:
                logger.exception("Ошибка при работе с соединением PostgreSQL")
                raise
            finally:
                logger.debug("Соединение с PostgreSQL закрывается")
    except Exception:
        logger.exception("Не удалось подключиться к PostgreSQL (сервер=%s, порт=%s, база=%s, пользователь=%s)",
                         settings.host, settings.port, settings.dbname, settings.user)
        raise


@_logged_operation
def init_db() -> None:
    """Create the application database and schema on the configured local server."""
    settings = load_settings()
    logger.info("Проверка базы PostgreSQL %s на сервере %s:%s", settings.dbname, settings.host, settings.port)
    with _connect("postgres") as admin:
        logger.info("Подключение к служебной базе PostgreSQL установлено")
        admin.autocommit = True
        exists = admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (settings.dbname,)).fetchone()
        if not exists:
            logger.info("Создаётся база PostgreSQL %s", settings.dbname)
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(settings.dbname)))
    statements = [part.strip() for part in SCHEMA.split(";") if part.strip()]
    with connect() as conn:
        for statement in statements:
            conn.execute(statement)
    logger.info("Схема TaskFlow проверена/создана")


def _quoted(values: tuple[str, ...]) -> str:
    return ", ".join("'" + value.replace("'", "''") + "'" for value in values)


SCHEMA = f"""
CREATE TABLE IF NOT EXISTS projects (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE CHECK (btrim(name) <> ''),
    description TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS tasks (
    id SERIAL PRIMARY KEY,
    title TEXT NOT NULL CHECK (btrim(title) <> ''),
    description TEXT NOT NULL DEFAULT '',
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    due_date DATE,
    priority TEXT NOT NULL CHECK (priority IN ({_quoted(PRIORITIES)})),
    status TEXT NOT NULL CHECK (status IN ({_quoted(STATUSES)})),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS tasks_project_id_idx ON tasks(project_id);
CREATE INDEX IF NOT EXISTS tasks_due_date_idx ON tasks(due_date);
CREATE TABLE IF NOT EXISTS tags (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE CHECK (btrim(name) <> '')
);
INSERT INTO tags (name) VALUES ('Учёба'),('Важно'),('Работа'),('Личное')
ON CONFLICT (name) DO NOTHING;
CREATE TABLE IF NOT EXISTS task_tags (
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (task_id, tag_id)
);
CREATE INDEX IF NOT EXISTS task_tags_tag_id_idx ON task_tags(tag_id);
CREATE TABLE IF NOT EXISTS workspace_settings (
    id SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id=1),
    workspace_name TEXT NOT NULL DEFAULT 'Моё локальное пространство',
    avatar BYTEA
);
INSERT INTO workspace_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING;
"""


@_logged_operation
def list_projects() -> list[str]:
    with connect() as conn:
        rows = conn.execute("SELECT name FROM projects ORDER BY id").fetchall()
    return [r[0] for r in rows]


@_logged_operation
def get_project(name: str):
    with connect() as conn:
        return conn.execute("SELECT name,description,created_at FROM projects WHERE name=%s", (name,)).fetchone()


@_logged_operation
def add_project(name: str, description: str = "") -> None:
    with connect() as conn:
        conn.execute("INSERT INTO projects(name,description) VALUES (%s,%s)", (name.strip(), description.strip()))


@_logged_operation
def update_project(old_name: str, name: str, description: str = "") -> None:
    with connect() as conn:
        conn.execute("UPDATE projects SET name=%s,description=%s WHERE name=%s", (name.strip(), description.strip(), old_name))


@_logged_operation
def delete_project(name: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM projects WHERE name=%s", (name,))


@_logged_operation
def list_tasks() -> list[Task]:
    query = """SELECT t.id,t.title,t.description,p.name,t.due_date,t.priority,t.status,
        COALESCE(tag_data.names, ARRAY[]::text[])
        FROM tasks t
        JOIN projects p ON p.id=t.project_id
        LEFT JOIN (
            SELECT tt.task_id, array_agg(g.name ORDER BY g.name) AS names
            FROM task_tags tt JOIN tags g ON g.id=tt.tag_id
            GROUP BY tt.task_id
        ) AS tag_data ON tag_data.task_id=t.id
        ORDER BY t.due_date NULLS LAST,t.id"""
    with connect() as conn:
        rows = conn.execute(query).fetchall()
    return [Task(title=r[1], project=r[3], due_date=r[4], priority=r[5], status=r[6], tags=list(r[7]),
                 task_id=str(r[0]), description=r[2]) for r in rows]


def _project_id(conn: psycopg.Connection, name: str) -> int:
    row = conn.execute("SELECT id FROM projects WHERE name=%s", (name,)).fetchone()
    if not row:
        raise ValueError(f"Проект «{name}» не найден")
    return row[0]


def _set_tags(conn: psycopg.Connection, task_id: int, names: list[str]) -> None:
    conn.execute("DELETE FROM task_tags WHERE task_id=%s", (task_id,))
    for name in dict.fromkeys(n.strip() for n in names if n.strip()):
        conn.execute("INSERT INTO tags(name) VALUES (%s) ON CONFLICT (name) DO NOTHING", (name,))
        tag_id = conn.execute("SELECT id FROM tags WHERE name=%s", (name,)).fetchone()[0]
        conn.execute("INSERT INTO task_tags(task_id,tag_id) VALUES (%s,%s)", (task_id, tag_id))


@_logged_operation
def add_task(task: Task) -> None:
    with connect() as conn:
        row = conn.execute("INSERT INTO tasks(title,description,project_id,due_date,priority,status) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
            (task.title.strip(), task.description, _project_id(conn, task.project), task.due_date, task.priority, task.status)).fetchone()
        task.task_id = str(row[0])
        _set_tags(conn, row[0], task.tags)


@_logged_operation
def add_tasks(tasks: list[Task], create_missing_projects: bool = False) -> None:
    """Insert imported tasks and their tags in a single transaction."""
    with connect() as conn:
        for task in tasks:
            if create_missing_projects:
                conn.execute(
                    "INSERT INTO projects(name,description) VALUES (%s,'') ON CONFLICT (name) DO NOTHING",
                    (task.project.strip(),),
                )
            row = conn.execute(
                "INSERT INTO tasks(title,description,project_id,due_date,priority,status) "
                "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id",
                (task.title.strip(), task.description, _project_id(conn, task.project),
                 task.due_date, task.priority, task.status),
            ).fetchone()
            task.task_id = str(row[0])
            _set_tags(conn, row[0], task.tags)


@_logged_operation
def update_task(task: Task) -> None:
    with connect() as conn:
        conn.execute("UPDATE tasks SET title=%s,description=%s,project_id=%s,due_date=%s,priority=%s,status=%s WHERE id=%s",
            (task.title.strip(), task.description, _project_id(conn, task.project), task.due_date,
             task.priority, task.status, int(task.task_id)))
        _set_tags(conn, int(task.task_id), task.tags)


@_logged_operation
def delete_task(task_id: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM tasks WHERE id=%s", (int(task_id),))


@_logged_operation
def list_tags() -> list[str]:
    with connect() as conn:
        rows = conn.execute("SELECT name FROM tags ORDER BY name").fetchall()
    return [r[0] for r in rows]


@_logged_operation
def add_tag(name: str) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO tags(name) VALUES (%s)", (name.strip(),))


@_logged_operation
def rename_tag(old: str, new: str) -> None:
    with connect() as conn:
        conn.execute("UPDATE tags SET name=%s WHERE name=%s", (new.strip(), old))


@_logged_operation
def delete_tag(name: str) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM tags WHERE name=%s", (name,))


@_logged_operation
def get_workspace() -> tuple[str, bytes | None]:
    with connect() as conn:
        row = conn.execute("SELECT workspace_name,avatar FROM workspace_settings WHERE id=1").fetchone()
    return (row[0], bytes(row[1]) if row[1] is not None else None)


@_logged_operation
def set_workspace(name: str, avatar: bytes | None) -> None:
    with connect() as conn:
        conn.execute("UPDATE workspace_settings SET workspace_name=%s,avatar=%s WHERE id=1", (name.strip(), avatar))
