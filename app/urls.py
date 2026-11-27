from django.urls import path
from ninja import NinjaAPI
from ninja.errors import AuthenticationError, HttpError

from . import views


api = NinjaAPI(title="УчЗд", docs_url="/docs", openapi_url="/openapi.json")
api.add_router("/api", views.router)


@api.exception_handler(AuthenticationError)
def authentication_error(request, error):
    response = api.create_response(request, {"detail": error.message}, status=401)
    response["WWW-Authenticate"] = "Bearer"
    return response


@api.exception_handler(HttpError)
def http_error(request, error):
    status = 422 if error.status_code == 400 else error.status_code
    return api.create_response(request, {"detail": error.message}, status=status)


urlpatterns = [
    path("", views.index, name="index"),
    path("", api.urls),
]
