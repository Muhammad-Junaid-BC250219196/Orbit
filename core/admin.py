from django.contrib import admin
from .models import Workspace, Audit, Event

admin.site.register([Workspace, Audit, Event])
