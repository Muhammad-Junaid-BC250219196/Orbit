from django.contrib import admin
from django.urls import path
from django.contrib.auth.views import LoginView, LogoutView
from django_ratelimit.decorators import ratelimit
from core import views as v

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "login/",
        ratelimit(key="ip", rate="15/m", method="POST")(
            LoginView.as_view(template_name="auth.html")
        ),
    ),
    path("logout/", LogoutView.as_view()),
    path("register/", v.register),
    path("", v.home),
    path("<int:w>/<slug:page>/", v.panel),
]
urlpatterns.append(path("media/<int:pk>/", v.download))
from core.linkedin import callback

urlpatterns.append(path("oauth/linkedin/", callback))
from core.billing import webhook

urlpatterns.append(path("stripe/", webhook))
