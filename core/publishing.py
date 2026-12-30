import os

import requests
from django.db import transaction
from django.utils import timezone

from .linkedin import cipher
from .models import Post, Workspace


def send(p):
    a = p.account
    r = requests.post(
        "https://api.linkedin.com/rest/posts",
        headers={
            "Authorization": "Bearer " + cipher().decrypt(bytes(a.token)).decode(),
            "LinkedIn-Version": os.environ["LI_VERSION"],
            "X-Restli-Protocol-Version": "2.0.0",
        },
        json=dict(
            author="urn:li:person:" + a.subject,
            commentary=p.text,
            visibility="PUBLIC",
            distribution=dict(
                feedDistribution="MAIN_FEED",
                targetEntities=[],
                thirdPartyDistributionChannels=[],
            ),
            lifecycleState="PUBLISHED",
            isReshareDisabledByAuthor=False,
        ),
        timeout=20,
    )
    r.raise_for_status()
    return r.headers["x-restli-id"]


def publish():
    if os.getenv("LIVE_PUBLISH") != "yes" or not os.getenv("LI_VERSION"):
        return
    for pk, w in Post.objects.filter(
        status="Scheduled", due__lte=timezone.now()
    ).values_list("pk", "brand__space_id"):
        with transaction.atomic():
            space = Workspace.objects.select_for_update().get(pk=w)
            p = (
                Post.objects.select_for_update()
                .filter(pk=pk, status="Scheduled", due__lte=timezone.now(), external="")
                .first()
            )
            if space.paused or not p:
                continue
            if (
                not p.account
                or p.account.brand_id != p.brand_id
                or p.account.expires <= timezone.now()
            ):
                p.status = "Reconnect required"
                p.save()
                continue
            p.status = "Sending"
            p.save()
        try:
            p.external = send(p)
            p.status = "Published" if p.external else "Check delivery"
        except Exception:
            p.status = "Check delivery"
        p.save()
        space.audit_set.create(action=f"Post {pk}: {p.status}")
