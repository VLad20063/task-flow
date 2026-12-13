"""Модель задачи и поддерживаемые значения полей."""

from dataclasses import dataclass, field
from datetime import date
from uuid import uuid4


def _russian_days(count: int) -> str:
    last_two = count % 100
    last_digit = count % 10
    if last_digit == 1 and last_two != 11:
        return "день"
    if 2 <= last_digit <= 4 and not 12 <= last_two <= 14:
        return "дня"
    return "дней"


@dataclass
class Task:
    title: str
    project: str
    due_date: date | None
    priority: str
    status: str
    tags: list[str] = field(default_factory=list)
    task_id: str = field(default_factory=lambda: str(uuid4()))
    description: str = ""

    @property
    def is_done(self) -> bool:
        return self.status == "Выполнено"

    @property
    def deadline_risk(self) -> str | None:
        """Risk level from the deadline: overdue or due within three days."""
        if self.is_done or self.due_date is None:
            return None
        days_left = (self.due_date - date.today()).days
        if days_left < 0:
            return "overdue"
        if days_left <= 3:
            return "soon"
        return None

    @property
    def deadline_risk_reason(self) -> str:
        if self.is_done or self.due_date is None:
            return ""
        days_left = (self.due_date - date.today()).days
        if days_left < 0:
            days_late = abs(days_left)
            return f"Просрочена на {days_late} {_russian_days(days_late)}"
        if days_left == 0:
            return "Срок сегодня, задача ещё не завершена"
        if days_left <= 3:
            return f"До срока {days_left} {_russian_days(days_left)}, задача ещё не завершена"
        return ""

    @property
    def is_overdue(self) -> bool:
        return self.deadline_risk == "overdue"


STATUSES = ("К выполнению", "В работе", "Выполнено")
PRIORITIES = ("Низкий", "Средний", "Высокий")
