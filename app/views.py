import secrets
from datetime import datetime, timedelta
from hashlib import sha256

from django.contrib.auth import authenticate, get_user_model
from django.db import IntegrityError
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from ninja import Router, Schema, Status
from ninja.errors import AuthenticationError, HttpError
from ninja.security import APIKeyCookie, HttpBearer
from pydantic import ConfigDict, Field


from .models import AuthSession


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
