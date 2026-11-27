# УчЗд

Небольшой REST API для личных задач на Django, Django Ninja и SQLite.

## Запуск

Из корня проекта с Python 3.11 или новее:

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver 127.0.0.1:3000
```

На Windows используй `.venv\Scripts\python.exe` вместо `.venv/bin/python`.
Swagger доступен на `/docs`, схема API на `/openapi.json`.
Миграции создают локальную базу `db.sqlite3`. Данные сохраняются между запусками.

## Маршруты

| Метод | Путь | Действие |
| --- | --- | --- |
| GET | `/api/health` | Проверить запуск |
| POST | `/api/users/register` | Создать пользователя |
| POST | `/api/auth/login` | Войти |
| POST | `/api/auth/logout` | Завершить текущую сессию |
| GET, PATCH | `/api/users/me` | Посмотреть профиль или сменить имя |
| GET, POST | `/api/tasks` | Посмотреть список или создать задачу |
| GET, PATCH, DELETE | `/api/tasks/{task_id}` | Посмотреть, изменить или удалить свою задачу |

Для регистрации и входа передай JSON с `username` и `password`.
Вход возвращает `access_token` на 24 часа и устанавливает одноимённую HttpOnly Cookie.
Токен можно передать через `Authorization: Bearer <токен>`. Если заголовок присутствует,
он имеет приоритет над Cookie. В Swagger токен вставляется через **Authorize**.

Для создания задачи достаточно `title`. Список поддерживает `status`, `priority`,
`search`, `limit` и `offset`. Чужие задачи недоступны.

Проект рассчитан на локальный учебный запуск. Для публичного развёртывания
понадобятся отдельные настройки безопасности.
