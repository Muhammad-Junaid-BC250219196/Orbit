import os
import secrets
import time
from urllib.parse import urlencode

import requests
from cryptography.fernet import Fernet
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone

from .models import Brand


def cipher():
    return Fernet(os.environ["TOKEN_KEY"])


def start(request, brand):
    state = secrets.token_urlsafe()
    request.session["oauth"] = [state, brand.pk, time.time()]
    params = dict(
        response_type="code",
        client_id=os.environ["LI_ID"],
        redirect_uri=os.environ["LI_CALLBACK"],
        scope="openid profile w_member_social",
        state=state,
    )
    return redirect(
        "https://www.linkedin.com/oauth/v2/authorization?" + urlencode(params)
    )


@login_required
def callback(request):
    state, b, t = request.session.pop("oauth", ["", 0, 0])
    if (
        not state
        or time.time() - t > 600
        or request.GET.get("state") != state
        or not request.GET.get("code")
    ):
        return HttpResponseBadRequest("Invalid or expired authorization")
    brand = get_object_or_404(
        Brand, pk=b, space__member__user=request.user, space__member__role="Owner"
    )
    try:
        r = requests.post(
            "https://www.linkedin.com/oauth/v2/accessToken",
            data=dict(
                grant_type="authorization_code",
                code=request.GET["code"],
                client_id=os.environ["LI_ID"],
                client_secret=os.environ["LI_SECRET"],
                redirect_uri=os.environ["LI_CALLBACK"],
            ),
            timeout=15,
        )
        r.raise_for_status()
        d = r.json()
        if "w_member_social" not in d.get("scope", "").replace(",", " ").split():
            raise ValueError()
        token = d["access_token"]
        r = requests.get(
            "https://api.linkedin.com/v2/userinfo",
            headers={"Authorization": "Bearer " + token},
            timeout=15,
        )
        r.raise_for_status()
        profile = r.json()
        from .billing import limits
        from .models import Account

        if (
            not brand.account_set.filter(
                platform="linkedin", subject=profile["sub"]
            ).exists()
            and Account.objects.filter(brand__space=brand.space).count()
            >= limits[brand.space.plan][2]
        ):
            raise ValueError()
        brand.account_set.update_or_create(
            platform="linkedin",
            subject=profile["sub"],
            defaults=dict(
                display=profile["name"][:120],
                token=cipher().encrypt(token.encode()),
                expires=timezone.now()
                + timezone.timedelta(seconds=int(d["expires_in"])),
            ),
        )
    except (ValueError, KeyError, requests.RequestException):
        messages.error(
            request,
            "Connection failed. Verify app credentials and publishing permissions.",
        )
    return redirect(f"/{brand.space_id}/social/")
