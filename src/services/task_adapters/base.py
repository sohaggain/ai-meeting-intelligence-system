"""Adapter interface for external task-management systems."""
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class CreatedTask:
    task_id: str
    task_url: str


class TaskAdapter(ABC):
    @abstractmethod
    def create_task(self, description: str, owner: str | None, due_date: str | None, priority: str) -> CreatedTask:
        ...
