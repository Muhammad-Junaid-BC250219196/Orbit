from django.contrib import admin

from .models import Audit, Event, Workspace

admin.site.register([Workspace, Audit, Event])
