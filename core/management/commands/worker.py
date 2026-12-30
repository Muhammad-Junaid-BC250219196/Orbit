import logging

from django.core.management.base import BaseCommand

from core.models import Job
from core.providers import run


class Command(BaseCommand):
    def handle(self, **opts):
        from core.publishing import publish

        publish()
        for j in Job.objects.filter(state__in=["Queued", "Polling"]).order_by("pk")[
            :20
        ]:
            if Job.objects.filter(pk=j.pk, state=j.state).update(state="Running"):
                try:
                    run(j)
                    j.save()
                except Exception as e:
                    logging.error("Generation %s failed: %s", j.pk, type(e).__name__)
                    Job.objects.filter(pk=j.pk).update(state="Failed")
