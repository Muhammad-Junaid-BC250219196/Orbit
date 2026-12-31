from django.core.management.base import BaseCommand

from core.models import Job
from core.publishing import publish
from core.runner import execute


class Command(BaseCommand):
    def handle(self, **opts):
        publish()
        for j in Job.objects.filter(state__in=["Queued", "Polling"]).order_by("pk")[
            :20
        ]:
            execute(j)
