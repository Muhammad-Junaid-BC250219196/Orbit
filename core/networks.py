"""Official OAuth endpoints. Never accept provider URLs or subjects from the browser."""

import base64
import hashlib
import json
import os
import secrets
import time
from urllib.parse import urlencode

import requests
from django.shortcuts import redirect
from django.utils import timezone

from .integrations import credentials
from .linkedin import cipher

GRAPH = "https://graph.facebook.com/v23.0"
TIK = "https://open.tiktokapis.com/v2"
PIN = "https://api.pinterest.com/v5"
YT = "https://www.googleapis.com/youtube/v3"
configs = {
    "linkedin": (
        "LI",
        "https://www.linkedin.com/oauth/v2/authorization",
        "https://www.linkedin.com/oauth/v2/accessToken",
        "openid profile w_member_social",
    ),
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
    client, secret, version = credentials(prefix)
    return bool(
        client
        and secret
        and (key != "linkedin" or version)
        and os.getenv("PUBLIC_URL")
        and os.getenv("TOKEN_KEY")
    )


def start(request, pending, sandbox=None):
    key = pending.platform
    prefix, url, _, scope = configs[key]
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    request.session["social_state"] = [key, state, verifier, pending.nonce, time.time()]
    if sandbox:
        request.session["social_state"].append(sandbox.pk)
    params = dict(
        response_type="code", scope=scope, redirect_uri=callback_url(key), state=state
    )
    params["client_key" if key == "tiktok" else "client_id"] = (
        json.loads(cipher().decrypt(bytes(sandbox.credentials)))[0]
        if sandbox
        else credentials(prefix)[0]
    )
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


def exchange(key, sandbox=None, **data):
    prefix, _, url, _ = configs[key]
    if sandbox and key == "tiktok":
        client, secret = json.loads(cipher().decrypt(bytes(sandbox.credentials)))
    else:
        client, secret, _ = credentials(prefix)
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
        fields = "id,name,username,about,access_token" + (
            ",instagram_business_account{id,username,biography}"
            if key == "instagram"
            else ""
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
                    profile.get("username") or profile["id"],
                    profile.get("biography") or profile.get("about", ""),
                )
    elif key == "linkedin":
        p = read("https://api.linkedin.com/v2/userinfo", token)
        yield p["sub"], p["name"], token, "", "", ""
    elif key == "x":
        p = read(
            "https://api.x.com/2/users/me", token, **{"user.fields": "description"}
        )["data"]
        yield p["id"], p["username"], token, "", p["username"], p.get("description", "")
    elif key == "youtube":
        p = read(YT + "/channels", token, part="snippet", mine="true")["items"][0]
        yield (
            p["id"],
            p["snippet"]["title"],
            token,
            "",
            p["snippet"].get("customUrl", ""),
            p["snippet"].get("description", ""),
        )
    elif key == "tiktok":
        p = read(TIK + "/user/info/", token, fields="open_id,display_name")["data"][
            "user"
        ]
        yield p["open_id"], p["display_name"], token, "", "", ""
    elif key == "pinterest":
        user = read(PIN + "/user_account", token)
        for p in read(PIN + "/boards", token)["items"]:
            if p.get("privacy") == "PUBLIC":
                yield (
                    p["id"],
                    p["name"],
                    token,
                    p["id"],
                    user["username"],
                    user.get("about", ""),
                )


def renew(a):
    if a.expires > timezone.now() + timezone.timedelta(minutes=3):
        return True
    if not a.refresh:
        return False
    sandbox = None
    if a.platform == "tiktok" and a.destination.startswith("sandbox-"):
        from .models import TikTokSandbox

        sandbox = TikTokSandbox.objects.filter(
            pk=a.destination[8:], space_id=a.brand.space_id
        ).first()
        if not sandbox:
            return False
    d = exchange(
        a.platform,
        sandbox=sandbox,
        grant_type="refresh_token",
        refresh_token=cipher().decrypt(bytes(a.refresh)).decode(),
    )
    a.token = cipher().encrypt(d["access_token"].encode())
    if d.get("refresh_token"):
        a.refresh = cipher().encrypt(d["refresh_token"].encode())
    a.expires = timezone.now() + timezone.timedelta(seconds=int(d["expires_in"]))
    a.save(update_fields=["token", "refresh", "expires"])
    return True
