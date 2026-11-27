from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def update_tasks(apps, schema_editor):
    tasks = apps.get_model("app", "Task").objects.using(schema_editor.connection.alias)
    tasks.filter(description__isnull=True).update(description="")
    tasks.filter(status="pending").update(status="todo")
    tasks.filter(status="completed").update(status="done")


def restore_statuses(apps, schema_editor):
    tasks = apps.get_model("app", "Task").objects.using(schema_editor.connection.alias)
    tasks.filter(status="todo").update(status="pending")
    tasks.filter(status="done").update(status="completed")


class Migration(migrations.Migration):
    dependencies = [("app", "0002_task")]

    operations = [
        migrations.RenameField("task", "user", "owner"),
        migrations.RunPython(update_tasks, restore_statuses),
        migrations.AlterField("task", "owner", models.ForeignKey(
            on_delete=django.db.models.deletion.CASCADE,
            to=settings.AUTH_USER_MODEL, verbose_name="Владелец",
        )),
        migrations.AlterField("task", "title", models.CharField("Название", max_length=150)),
        migrations.AlterField("task", "description", models.TextField("Описание", blank=True)),
        migrations.AlterField("task", "status", models.CharField(
            "Статус", max_length=20, default="todo",
            choices=[("todo", "Новая"), ("in_progress", "В работе"), ("done", "Выполнена")],
        )),
        migrations.AlterField("task", "created_at", models.DateTimeField("Создана", auto_now_add=True)),
        migrations.AlterField("task", "updated_at", models.DateTimeField("Изменена", auto_now=True)),
        migrations.AlterModelOptions("task", {
            "ordering": ["-created_at", "-id"],
            "verbose_name": "задача",
            "verbose_name_plural": "задачи",
        }),
        migrations.RemoveField("task", "priority"),
        migrations.RemoveField("task", "due_date"),
        migrations.DeleteModel("AuthSession"),
    ]
