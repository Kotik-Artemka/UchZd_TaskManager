import secrets
from datetime import date, datetime, timedelta
from hashlib import sha256
from typing import Annotated

from django.contrib.auth import authenticate, get_user_model
from django.db import IntegrityError
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from ninja import Path, Query, Router, Schema, Status
from ninja.errors import AuthenticationError, HttpError
from ninja.security import APIKeyCookie, HttpBearer
from pydantic import ConfigDict, Field, StringConstraints, field_validator


from .models import AuthSession, Task, TaskPriority, TaskStatus


SESSION_SECONDS = 86400
COOKIE_NAME = "access_token"
User = get_user_model()
router = Router()


class Input(Schema):
    model_config = ConfigDict(extra="forbid")


class ProfileInput(Input):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-z0-9_]+$")


class Credentials(ProfileInput):
    password: str = Field(min_length=8, max_length=128)


class Profile(Schema):
    id: int
    username: str
    created_at: datetime = Field(validation_alias="date_joined")


class Token(Schema):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = SESSION_SECONDS


def index(request):
    return render(request, "index.html")


def session_for(token):
    if token:
        return AuthSession.objects.select_related("user").filter(
            token_hash=sha256(token.encode()).hexdigest(),
            expires_at__gt=timezone.now(),
        ).first()


class BearerSession(HttpBearer):
    def __call__(self, request):
        header = request.headers.get("Authorization")
        if header is None:
            return None
        parts = header.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise AuthenticationError()
        session = self.authenticate(request, parts[1])
        if session is None:
            raise AuthenticationError()
        return session

    def authenticate(self, request, token):
        return session_for(token)


class CookieSession(APIKeyCookie):
    param_name = COOKIE_NAME

    def authenticate(self, request, key):
        return session_for(key)


session_auth = [BearerSession(), CookieSession(csrf=False)]


@router.get("/health")
def health(request):
    return {"status": "ok"}


@router.post("/users/register", response={201: Profile}, tags=["Профиль"])
def register(request, payload: Credentials):
    try:
        user = User.objects.create_user(**payload.model_dump())
    except IntegrityError:
        raise HttpError(409, "Имя пользователя уже занято")
    return Status(201, user)


@router.post("/auth/login", response=Token, tags=["Сессии"])
def login(request, payload: Credentials, response: HttpResponse):
    user = authenticate(request, **payload.model_dump())
    if user is None:
        raise AuthenticationError(message="Неверное имя пользователя или пароль")
    token = secrets.token_urlsafe(32)
    AuthSession.objects.create(
        user=user,
        token_hash=sha256(token.encode()).hexdigest(),
        expires_at=timezone.now() + timedelta(seconds=SESSION_SECONDS),
    )
    response.set_cookie(
        COOKIE_NAME, token, max_age=SESSION_SECONDS, httponly=True,
        samesite="Lax", secure=request.is_secure(),
    )
    return {"access_token": token}


@router.post("/auth/logout", auth=session_auth, response={204: None}, tags=["Сессии"])
def logout(request, response: HttpResponse):
    request.auth.delete()
    response.delete_cookie(COOKIE_NAME, samesite="Lax")
    return Status(204, None)


@router.get("/users/me", auth=session_auth, response=Profile, tags=["Профиль"])
def profile(request):
    return request.auth.user


@router.patch("/users/me", auth=session_auth, response=Profile, tags=["Профиль"])
def rename(request, payload: ProfileInput):
    user = request.auth.user
    user.username = payload.username
    try:
        user.save(update_fields=["username"])
    except IntegrityError:
        raise HttpError(409, "Имя пользователя уже занято")
    return user


TaskTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
TaskDescription = Annotated[str, StringConstraints(max_length=2000)]


class TaskFields(Input):
    description: TaskDescription | None = None
    due_date: date | None = None

    @field_validator("due_date", mode="before")
    @classmethod
    def check_date(cls, value):
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Укажите дату в формате YYYY-MM-DD")
        parsed = date.fromisoformat(value)
        if value != parsed.isoformat():
            raise ValueError("Укажите дату в формате YYYY-MM-DD")
        return parsed


class NewTask(TaskFields):
    title: TaskTitle
    status: TaskStatus = TaskStatus.PENDING
    priority: TaskPriority = TaskPriority.MEDIUM


class TaskUpdate(TaskFields):
    title: TaskTitle = Field(default=None)
    status: TaskStatus = Field(default=None)
    priority: TaskPriority = Field(default=None)


class TaskResponse(Schema):
    id: int
    user_id: int
    title: str
    description: str | None
    status: TaskStatus
    priority: TaskPriority
    due_date: date | None
    created_at: datetime
    updated_at: datetime


class TaskFilters(Schema):
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    search: TaskTitle | None = None
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class TaskPage(Schema):
    items: list[TaskResponse]
    total: int
    limit: int
    offset: int


TaskId = Annotated[int, Path(gt=0)]


def own_tasks(request):
    return Task.objects.filter(user_id=request.auth.user_id)


def own_task(request, task_id):
    try:
        return own_tasks(request).get(pk=task_id)
    except Task.DoesNotExist:
        raise HttpError(404, "Задача не найдена")


@router.post("/tasks", auth=session_auth, response={201: TaskResponse}, tags=["Задачи"])
def create_task(request, payload: NewTask):
    now = timezone.now()
    task = Task.objects.create(
        user_id=request.auth.user_id,
        created_at=now,
        updated_at=now,
        **payload.model_dump(),
    )
    return Status(201, task)


@router.get("/tasks", auth=session_auth, response=TaskPage, tags=["Задачи"])
def list_tasks(request, filters: Query[TaskFilters]):
    conditions = filters.model_dump(include={"status", "priority"}, exclude_none=True)
    tasks = own_tasks(request).filter(**conditions).order_by("-id")
    if filters.search is not None:
        tasks = tasks.filter(title__icontains=filters.search)
    total = tasks.count()
    start = filters.offset
    stop = min(start + filters.limit, total)
    return {
        "items": list(tasks[start:stop]) if start < total else [],
        "total": total,
        "limit": filters.limit,
        "offset": start,
    }


@router.get("/tasks/{task_id}", auth=session_auth, response=TaskResponse, tags=["Задачи"])
def read_task(request, task_id: TaskId):
    return own_task(request, task_id)


@router.patch("/tasks/{task_id}", auth=session_auth, response=TaskResponse, tags=["Задачи"])
def update_task(request, task_id: TaskId, payload: TaskUpdate):
    task = own_task(request, task_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HttpError(422, "Передайте хотя бы одно поле задачи")
    for field, value in changes.items():
        setattr(task, field, value)
    task.updated_at = timezone.now()
    task.save(update_fields=[*changes, "updated_at"])
    return task


@router.delete("/tasks/{task_id}", auth=session_auth, response={204: None}, tags=["Задачи"])
def delete_task(request, task_id: TaskId):
    own_task(request, task_id).delete()
    return Status(204, None)
