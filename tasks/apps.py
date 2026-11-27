from django.apps import AppConfig


class TasksConfig(AppConfig):
    name = "tasks"
    # Keep the original migration history and SQLite tables after the package rename.
    label = "app"
    verbose_name = "Задачи"
