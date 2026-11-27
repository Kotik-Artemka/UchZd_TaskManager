import os
import secrets

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.db import migrations


def create_demo_admin(apps, schema_editor):
    username = os.environ.get("UCHZD_ADMIN_USERNAME", "uchzd_admin")
    password = os.environ.get("UCHZD_ADMIN_PASSWORD")
    if not password and not settings.DEBUG:
        return

    User = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
    users = User.objects.using(schema_editor.connection.alias)
    generated_password = None
    if not password:
        generated_password = secrets.token_urlsafe(24)
        password = generated_password

    user, created = users.get_or_create(
        username=username,
        defaults={
            "password": make_password(password),
            "is_staff": True,
            "is_superuser": True,
        },
    )
    if not created and not (user.is_active and user.is_staff and user.is_superuser):
        raise RuntimeError(
            f"Имя {username!r} уже занято. Укажи другое имя в UCHZD_ADMIN_USERNAME."
        )
    if created and generated_password:
        print(f"\nЛокальный суперпользователь: {username}\nПароль: {generated_password}")


class Migration(migrations.Migration):
    dependencies = [("app", "0003_web_tasks")]
    operations = [migrations.RunPython(create_demo_admin, migrations.RunPython.noop)]
