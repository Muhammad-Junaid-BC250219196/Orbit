import os

import requests
from django.db import transaction
from django.utils import timezone

from .integrations import credentials
from .linkedin import cipher
from .models import Post, Workspace


def send(p):
    if p.account.platform != "linkedin":
        from .delivery import deliver

        return deliver(p)
    a = p.account
    r = requests.post(
        "https://api.linkedin.com/rest/posts",
        headers={
            "Authorization": "Bearer " + cipher().decrypt(bytes(a.token)).decode(),
            "LinkedIn-Version": credentials("LI")[2],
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


def publish(workspace=None):
    if os.getenv("LIVE_PUBLISH") != "yes":
        return
    from .delivery import validate
    from .networks import renew

    queue = Post.objects.filter(brand__space__paused=False)
    if workspace:
        queue = queue.filter(brand__space=workspace)
    for pk, w in queue.filter(status="Scheduled", due__lte=timezone.now()).values_list(
        "pk", "brand__space_id"
    )[:5]:
        with transaction.atomic():
            space = Workspace.objects.select_for_update().get(pk=w)
            p = (
                Post.objects.select_for_update()
                .filter(pk=pk, status="Scheduled", due__lte=timezone.now(), external="")
                .first()
            )
            if space.paused or not p:
                continue
            if not p.approved_by_id or p.approved_version != p.version:
                p.status = "Review"
                p.save()
                continue
            try:
                valid = (
                    p.account
                    and p.account.brand_id == p.brand_id
                    and not validate(p, p.account)
                    and renew(p.account)
                )
            except (requests.RequestException, ValueError, KeyError):
                valid = False
            if not valid:
                p.status = "Reconnect required"
                p.save()
                continue
            p.status = "Sending"
            p.save()
        try:
            p.external = send(p)
            p.status = (
                "Submitted"
                if p.account.platform in ("tiktok", "youtube")
                else "Published"
            )
            if not p.external:
                p.status = "Check delivery"
        except Exception:
            p.status = "Check delivery"
        p.save()
        space.audit_set.create(action=f"Post {pk}: {p.status}")
