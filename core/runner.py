import logging
import os
import secrets
import subprocess
from xml.etree.ElementTree import ParseError

import requests
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import DatabaseError
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from .discovery import prepare_review, search
from .models import Job, Post, Preferences, Workspace
from .providers import run
from .publishing import publish


def execute(j):
    if not Job.objects.filter(
        pk=j.pk, state__in=["Queued", "Polling"], state=j.state
    ).update(state="Running"):
        return
    try:
        run(j)
        j.save()
    except Exception as exc:
        logging.getLogger(__name__).error("Job %d: %s", j.pk, type(exc).__name__)
        Job.objects.filter(pk=j.pk).update(
            state="Failed",
            result="Check provider access, prompt and media size (3.8 MB maximum).",
        )


@login_required
@require_POST
def process(request, w, pk):
    j = get_object_or_404(
        Job,
        pk=pk,
        brand__space_id=w,
        brand__space__member__user=request.user,
        brand__space__member__role__in=["Owner", "Editor"],
    )
    execute(j)
    return redirect(f"/{w}/{j.kind}/")


@login_required
@require_POST
def dispatch(request, w):
    space = get_object_or_404(
        Workspace, pk=w, member__user=request.user, member__role="Owner"
    )
    publish(space)
    return redirect(f"/{w}/calendar/")


def cron(request):
    secret = os.getenv("CRON_SECRET")
    if not secret or not secrets.compare_digest(
        request.headers.get("Authorization", "").encode(), ("Bearer " + secret).encode()
    ):
        return HttpResponse(status=403)
    publish()
    today = timezone.now().date()
    for pref in (
        Preferences.objects.filter(daily=True)
        .exclude(last=today)
        .order_by("last", "pk")[:8]
    ):
        try:
            count = search(pref.brand, pref.query)
            if count and pref.prepare:
                prepare_review(pref.brand, pref.query, pref.channel)
            pref.last = today
            pref.save(update_fields=["last"])
        except (
            ValueError,
            requests.RequestException,
            DatabaseError,
            ParseError,
            OSError,
            subprocess.SubprocessError,
        ):
            continue
    for job in Job.objects.filter(state__in=["Queued", "Polling"]).order_by("pk")[:2]:
        execute(job)
    return JsonResponse({"ok": True})


def response(j, download=False):
    r = HttpResponse(bytes(j.payload), content_type=j.mime)
    r["Cache-Control"] = "private, no-store"
    if download:
        r["Content-Disposition"] = 'attachment; filename="orbit-%d.%s"' % (
            j.pk,
            j.mime.split("/")[1],
        )
    return r


def share(request, signature):
    try:
        pk, version, media = signing.loads(signature, salt="instagram", max_age=900)
    except signing.BadSignature:
        raise Http404
    p = get_object_or_404(
        Post,
        pk=pk,
        version=version,
        approved_version=version,
        media_id=media,
        status__in=["Sending", "Published"],
        account__platform="instagram",
    )
    return response(p.media)
