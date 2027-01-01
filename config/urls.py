from pathlib import Path

from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.http import HttpResponse
from django.urls import path
from django_ratelimit.decorators import ratelimit

from core import connections, integrations, portal, runner, setup
from core import views as v
from core.billing import webhook

signature = Path(__file__).with_name("tiktoki70HaqP4dZdvXEolDqf4OfIWEwMz323Q.txt")


def tiktok_verification(request):
    return HttpResponse(signature.read_bytes(), content_type="text/plain")


urlpatterns = [
    path(signature.name, tiktok_verification),
    path("tiktok-test/", connections.sandbox_login),
    path("integrations/", integrations.integrations),
    path("admin/", admin.site.urls),
    path(
        "login/",
        ratelimit(key="ip", rate="15/m", method="POST")(
            LoginView.as_view(template_name="auth.html")
        ),
    ),
    path("logout/", LogoutView.as_view()),
    path("register/", v.register),
    path("", portal.public),
    path("dashboard/", v.home),
    *[path(f"{key}/", portal.public, {"page": key}) for key in portal.pages],
    path("profiles/", v.profiles),
    path("<int:w>/<slug:page>/", v.panel),
]
urlpatterns.append(path("media/<int:pk>/", v.download))


urlpatterns.append(path("stripe/", webhook))
urlpatterns.append(path("api/v1/health/", v.health))
urlpatterns.append(path("oauth/<slug:key>/", connections.callback))
urlpatterns += [
    path("api/v1/cron/", runner.cron),
    path("share/<str:signature>/", runner.share),
    path("run/<int:w>/<int:pk>/", runner.process),
    path("dispatch/<int:w>/", runner.dispatch),
]

urlpatterns += [
    path("desk/<int:w>/", connections.desk),
    path("connect/", connections.landing),
    path("connect/<int:w>/<slug:key>/", connections.begin),
    path("authorize/<slug:nonce>/", connections.authorize),
    path("confirm/<slug:nonce>/", connections.confirm),
]
urlpatterns += [
    path("setup/<int:w>/<slug:key>/", setup.guide),
    path("setup/<int:w>/<slug:key>/draft/", setup.try_draft),
]
