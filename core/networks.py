"""Official OAuth endpoints. Never accept provider URLs or subjects from the browser."""

import base64
import hashlib
import os
import secrets
import time
from urllib.parse import urlencode

import requests
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone

from .billing import limits
from .linkedin import cipher
from .models import Account, Brand, Workspace

GRAPH = "https://graph.facebook.com/v23.0"
TIK = "https://open.tiktokapis.com/v2"
PIN = "https://api.pinterest.com/v5"
YT = "https://www.googleapis.com/youtube/v3"
configs = {
    "facebook": (
        "META",
        "https://www.facebook.com/v23.0/dialog/oauth",
        GRAPH + "/oauth/access_token",
        "pages_show_list,pages_read_engagement,pages_manage_posts",
    ),
    "instagram": (
        "META",
        "https://www.facebook.com/v23.0/dialog/oauth",
        GRAPH + "/oauth/access_token",
        "pages_show_list,pages_read_engagement,instagram_basic,instagram_content_publish",
    ),
    "youtube": (
        "GOOGLE",
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly",
    ),
    "x": (
        "X",
        "https://x.com/i/oauth2/authorize",
        "https://api.x.com/2/oauth2/token",
        "tweet.read tweet.write users.read offline.access",
    ),
    "tiktok": (
        "TIKTOK",
        "https://www.tiktok.com/v2/auth/authorize/",
        TIK + "/oauth/token/",
        "user.info.basic,video.upload",
    ),
    "pinterest": (
        "PINTEREST",
        "https://www.pinterest.com/oauth/",
        PIN + "/oauth/token",
        "user_accounts:read,boards:read,pins:write",
    ),
}


def callback_url(key):
    return os.getenv("PUBLIC_URL", "").rstrip("/") + "/oauth/" + key + "/"


def ready(key):
    prefix = configs[key][0]
    return all(
        os.getenv(k)
        for k in [prefix + "_ID", prefix + "_SECRET", "PUBLIC_URL", "TOKEN_KEY"]
    )


def start(request, brand, key):
    prefix, url, _, scope = configs[key]
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    request.session["social_state"] = [key, state, verifier, brand.pk, time.time()]
    params = dict(
        response_type="code", scope=scope, redirect_uri=callback_url(key), state=state
    )
    params["client_key" if key == "tiktok" else "client_id"] = os.environ[
        prefix + "_ID"
    ]
    if key == "youtube":
        params.update(access_type="offline", prompt="consent")
    if key == "x":
        params.update(
            code_challenge_method="S256",
            code_challenge=base64.urlsafe_b64encode(
                hashlib.sha256(verifier.encode()).digest()
            )
            .decode()
            .rstrip("="),
        )
    return redirect(url + "?" + urlencode(params))


def exchange(key, **data):
    prefix, _, url, _ = configs[key]
    client = os.environ[prefix + "_ID"]
    secret = os.environ[prefix + "_SECRET"]
    auth = None
    if key in ["pinterest", "x"]:
        auth = (client, secret)
    else:
        data["client_secret"] = secret
    if key != "pinterest":
        data["client_key" if key == "tiktok" else "client_id"] = client
    r = requests.post(url, data=data, auth=auth, timeout=20)
    r.raise_for_status()
    return r.json()


def read(url, token, **params):
    r = requests.get(
        url, headers={"Authorization": "Bearer " + token}, params=params, timeout=20
    )
    r.raise_for_status()
    return r.json()


def identities(key, token):
    if key in ("facebook", "instagram"):
        fields = "id,name,access_token" + (
            ",instagram_business_account{id,username}" if key == "instagram" else ""
        )
        for page in read(GRAPH + "/me/accounts", token, fields=fields)["data"]:
            profile = (
                page if key == "facebook" else page.get("instagram_business_account")
            )
            if profile:
                yield (
                    profile["id"],
                    profile.get("username") or page["name"],
                    page["access_token"],
                    "",
                )
    elif key == "x":
        p = read("https://api.x.com/2/users/me", token)["data"]
        yield p["id"], p["username"], token, ""
    elif key == "youtube":
        p = read(YT + "/channels", token, part="snippet", mine="true")["items"][0]
        yield p["id"], p["snippet"]["title"], token, ""
    elif key == "tiktok":
        p = read(TIK + "/user/info/", token, fields="open_id,display_name")["data"][
            "user"
        ]
        yield p["open_id"], p["display_name"], token, ""
    elif key == "pinterest":
        for p in read(PIN + "/boards", token)["items"]:
            if p.get("privacy") == "PUBLIC":
                yield p["id"], p["name"], token, p["id"]


@login_required
def callback(request, key):
    saved = request.session.pop("social_state", None)
    if (
        not saved
        or saved[0] != key
        or not secrets.compare_digest(
            saved[1].encode(), request.GET.get("state", "").encode()
        )
        or time.time() - saved[4] > 600
        or not request.GET.get("code")
    ):
        return HttpResponseBadRequest("Invalid or expired authorization.")
    b = get_object_or_404(
        Brand,
        pk=saved[3],
        space__member__user=request.user,
        space__member__role="Owner",
    )
    try:
        params = dict(
            code=request.GET["code"],
            grant_type="authorization_code",
            redirect_uri=callback_url(key),
        )
        if key == "x":
            params["code_verifier"] = saved[2]
        d = exchange(key, **params)
        if d.get("scope") and not set(
            configs[key][3].replace(",", " ").split()
        ).issubset(d["scope"].replace(",", " ").split()):
            raise ValueError()
        options = list(identities(key, d["access_token"]))
        if not options:
            raise ValueError()
        with transaction.atomic():
            space = Workspace.objects.select_for_update().get(pk=b.space_id)
            if not space.member_set.filter(user=request.user, role="Owner").exists():
                raise ValueError()
            available = (
                limits[space.plan][2]
                - Account.objects.filter(brand__space=space).count()
            )
            for subject, name, token, target in options:
                account = b.account_set.filter(platform=key, subject=subject).first()
                if not account:
                    if available <= 0:
                        messages.warning(
                            request,
                            "Account limit reached. Some accounts were skipped.",
                        )
                        break
                    account = Account(brand=b, platform=key, subject=subject)
                    available -= 1
                account.token = cipher().encrypt(token.encode())
                if d.get("refresh_token"):
                    account.refresh = cipher().encrypt(d["refresh_token"].encode())
                account.display = (key.title() + " · " + name)[:120]
                account.destination = target
                account.expires = timezone.now() + timezone.timedelta(
                    seconds=int(d.get("expires_in", 3600))
                )
                account.save()
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
        messages.error(
            request, "Could not connect. Check app permissions and eligible accounts."
        )
    return redirect(f"/{b.space_id}/social/")


def renew(a):
    if a.expires > timezone.now() + timezone.timedelta(minutes=3):
        return True
    if not a.refresh:
        return False
    d = exchange(
        a.platform,
        grant_type="refresh_token",
        refresh_token=cipher().decrypt(bytes(a.refresh)).decode(),
    )
    a.token = cipher().encrypt(d["access_token"].encode())
    if d.get("refresh_token"):
        a.refresh = cipher().encrypt(d["refresh_token"].encode())
    a.expires = timezone.now() + timezone.timedelta(seconds=int(d["expires_in"]))
    a.save(update_fields=["token", "refresh", "expires"])
    return True
