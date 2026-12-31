"""Validate production prerequisites before replacing the live deployment."""

import os
import subprocess
import sys


def build():
    os.environ["VERCEL"] = "1"
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    from django.conf import settings

    django.setup()
    if not os.getenv("SECRET_KEY") and not os.getenv("DJANGO_SECRET_KEY"):
        raise SystemExit("Configure SECRET_KEY in Vercel.")
    if settings.DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
        raise SystemExit("Connect PostgreSQL using DATABASE_URL or POSTGRES_URL.")
    command = [sys.executable, "manage.py"]
    subprocess.run([*command, "check", "--deploy"], check=True)
    if os.getenv("VERCEL_ENV") == "production":
        subprocess.run([*command, "migrate", "--noinput"], check=True)


if __name__ == "__main__":
    build()
