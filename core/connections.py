"""URL hints identify the requested profile. Only OAuth establishes control."""

import json
import re
import secrets
import time
from urllib.parse import parse_qs, urlsplit

import requests
from cryptography.fernet import InvalidToken
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters

from . import networks
from .billing import limits
from .linkedin import cipher
from .models import Account, ConnectionRequest, Workspace

platforms = {
    "facebook": (
        "Facebook",
        "facebook.com",
        "yourpage",
        "Personal profiles support manual sharing. Only a Facebook Page you manage can use automatic publishing.",
        "f",
    ),
    "instagram": (
        "Instagram",
        "instagram.com",
        "yourname",
        "Use a professional account linked to a Facebook Page.",
        "◎",
    ),
    "tiktok": (
        "TikTok",
        "tiktok.com",
        "@yourname",
        "Videos go to your TikTok inbox for the final posting step.",
        "♪",
    ),
    "linkedin": (
        "LinkedIn",
        "linkedin.com",
        "in/yourname",
        "Connect your personal member profile for text posts.",
        "in",
    ),
    "youtube": (
        "YouTube",
        "youtube.com",
        "@yourchannel",
        "Choose the YouTube channel for your videos.",
        "▶",
    ),
    "x": (
        "X",
        "x.com",
        "yourname",
        "Connect a personal or professional account for text posts.",
        "𝕏",
    ),
    "pinterest": (
        "Pinterest",
        "pinterest.com",
        "yourname",
        "Choose a public board for image Pins.",
        "P",
    ),
}


def normalize(key, raw):
    host = platforms[key][1]
    raw = raw.strip()
    link = urlsplit(raw if "://" in raw else "https://" + raw)
    domain = link.netloc.lower().removeprefix("www.").removeprefix("m.")
    if key == "x" and domain == "twitter.com":
        domain = host
    if link.scheme not in ["http", "https"] or domain != host:
        raise ValueError()
    path = link.path.strip("/")
    if key == "facebook" and path == "profile.php":
        ids = parse_qs(link.query, keep_blank_values=True).get("id", [])
        if len(ids) != 1 or not re.fullmatch(r"[1-9][0-9]{0,24}", ids[0]):
            raise ValueError()
        return "https://facebook.com/profile.php?id=" + ids[0]
    if key == "facebook" and re.fullmatch(r"people/[\w.-]+/[1-9][0-9]{0,24}", path):
        return "https://facebook.com/profile.php?id=" + path.split("/")[-1]
    if key == "linkedin":
        if not path.startswith("in/"):
            raise ValueError()
        path = path[3:]
    elif key == "youtube" and path.startswith("channel/"):
        path = path[8:]
    elif key in ("youtube", "tiktok") and not path.startswith("@"):
        raise ValueError()
    handle = path.removeprefix("@")
    if not re.fullmatch(r"[\w-][\w.-]{0,119}", handle) or handle.lower() in [
        "watch",
        "reel",
        "reels",
        "stories",
        "explore",
        "p",
        "login",
        "share",
        "settings",
        "home",
        "shorts",
        "profile.php",
        "intent",
        "groups",
        "pages",
        "i",
    ]:
        raise ValueError()
    return "https://" + host + "/" + link.path.strip("/")


def active(request, space):
    m = get_object_or_404(space.member_set, user=request.user, role="Owner")
    return (
        space.brand_set.filter(
            pk=m.active_profile_id or request.session.get(f"b{space.pk}")
        ).first()
        or space.brand_set.first()
    )


def cards(user, space, brand):
    saved = {
        p.platform: p
        for p in ConnectionRequest.objects.filter(
            owner=user, space=space, brand=brand
        ).exclude(url="")
    }
    return [
        dict(
            key=k,
            name=v[0],
            site="https://" + v[1] + "/",
            icon=v[4],
            hint=v[3],
            pending=saved.get(k),
            ready=networks.ready(k),
            sandbox=bool(k == "tiktok" and brand and brand.account_set.filter(platform=k, destination__startswith="sandbox-").exists()),
        )
        for k, v in platforms.items()
    ]


@login_required
def landing(request):
    m = request.user.member_set.filter(role="Owner").order_by("pk").first()
    if not m:
        raise PermissionDenied
    return redirect(f"/{m.space_id}/social/")


@login_required
@never_cache
def begin(request, w, key):
    if key not in platforms:
        raise Http404
    space = get_object_or_404(Workspace, pk=w)
    brand = active(request, space)
    name, host, example, hint, icon = platforms[key]
    rows = ConnectionRequest.objects.filter(
        owner=request.user, space=space, brand=brand, platform=key
    )
    rows = rows.exclude(url="")
    pending = rows.first()
    value = pending.url if pending else ""
    manual = key == "facebook" and (
        pending.manual if pending else (not brand or brand.personal)
    )
    error = ""
    if request.method == "POST":
        if request.POST.get("profile", "") != str(brand.pk if brand else ""):
            return HttpResponseBadRequest("Active profile changed. Please reload.")
        if request.POST.get("direct"):
            if not networks.ready(key):
                messages.info(
                    request,
                    f"{name} sign-in is unavailable. You can still prepare a draft.",
                )
                return redirect(f"/setup/{w}/{key}/")
            with transaction.atomic():
                Workspace.objects.select_for_update().get(pk=w)
                ConnectionRequest.objects.filter(
                    owner=request.user, space=space, brand=brand, platform=key, url=""
                ).delete()
                direct = ConnectionRequest.objects.create(
                    owner=request.user,
                    space=space,
                    brand=brand,
                    platform=key,
                    url="",
                    nonce=secrets.token_urlsafe(32),
                )
            return networks.start(request, direct)
        if request.POST.get("cancel"):
            rows.delete()
            return redirect(f"/{w}/social/")
        value = request.POST.get("url", "")
        manual = (
            key == "facebook"
            and request.POST.get("kind", "personal" if manual else "page") == "personal"
        )
        try:
            value = normalize(key, value)
        except ValueError:
            error = f"Enter the {name} profile URL like https://{host}/{example}."
            if key == "facebook":
                error = "Use facebook.com/username or facebook.com/profile.php?id=123456789. Copy the full profile link, including the numeric ID."
        if not error:
            with transaction.atomic():
                Workspace.objects.select_for_update().get(pk=w)
                rows.delete()
                pending = ConnectionRequest.objects.create(
                    owner=request.user,
                    space=space,
                    brand=brand,
                    platform=key,
                    manual=manual,
                    url=value,
                    nonce=secrets.token_urlsafe(32),
                )
            return redirect(f"/authorize/{pending.nonce}/")
    return render(
        request,
        "connect.html",
        dict(
            stage="url",
            key=key,
            manual=manual,
            ready=networks.ready(key),
            name=name,
            icon=icon,
            hint=hint,
            example="https://" + host + "/" + example,
            value=value,
            brand=brand,
            w=w,
            error=error,
            pending=pending,
        ),
    )


def pending_for(request, nonce):
    return get_object_or_404(
        ConnectionRequest,
        nonce=nonce,
        owner=request.user,
        space__member__user=request.user,
        space__member__role="Owner",
    )


def valid(p):
    return timezone.now() - p.created < timezone.timedelta(minutes=15)


@login_required
@never_cache
def authorize(request, nonce):
    p = pending_for(request, nonce)
    key = p.platform
    name, _, _, hint, icon = platforms[key]
    if not p.url:
        messages.info(request, "Choose Connect again to restart sign-in.")
        return redirect(f"/{p.space_id}/social/")
    ready = not p.manual and networks.ready(key)
    if request.method == "POST" and valid(p) and ready:
        return networks.start(request, p)
    return render(
        request,
        "connect.html",
        dict(
            stage="authorize",
            key=key,
            pending=p,
            name=name,
            icon=icon,
            hint=hint,
            w=p.space_id,
            brand=p.brand,
            ready=ready,
            expired=not valid(p),
            link=request.build_absolute_uri(request.path),
        ),
    )


@login_required
@never_cache
def callback(request, key):
    saved = request.session.pop("social_state", None)
    if (
        not saved
        or key != saved[0]
        or not secrets.compare_digest(
            saved[1].encode(), request.GET.get("state", "").encode()
        )
        or time.time() - saved[4] > 600
    ):
        return HttpResponseBadRequest(
            "Invalid or expired authorization. Start again from Social accounts."
        )
    p = pending_for(request, saved[3])
    retry = f"/authorize/{p.nonce}/" if p.url else f"/{p.space_id}/social/"
    if not valid(p) or not request.GET.get("code"):
        messages.error(
            request, "Authorization cancelled or expired. No account was added."
        )
        return redirect(retry)
    try:
        args = dict(
            code=request.GET["code"],
            grant_type="authorization_code",
            redirect_uri=networks.callback_url(key),
        )
        if key == "x":
            args["code_verifier"] = saved[2]
        sandbox = None
        if key == "tiktok" and len(saved) == 6:
            from .models import TikTokSandbox

            sandbox = get_object_or_404(
                TikTokSandbox, pk=saved[5], owner=request.user, space=p.space
            )
        data = networks.exchange(key, sandbox=sandbox, **args)
        granted = set(data.get("scope", "").replace(",", " ").split())
        if (
            granted
            and not set(networks.configs[key][3].replace(",", " ").split()) <= granted
        ):
            raise ValueError()
        expected = p.url.split("/")[-1].lstrip("@").casefold()
        if key == "facebook" and urlsplit(p.url).path == "/profile.php":
            expected = parse_qs(urlsplit(p.url).query)["id"][0]
        choices = []
        for subject, name, token, target, handle, bio in networks.identities(
            key, data["access_token"]
        ):
            if (
                expected
                and handle
                and expected
                not in [
                    handle.lstrip("@").casefold(),
                    subject.casefold(),
                ]
            ):
                continue
            if (
                key == "youtube"
                and "/channel/" in p.url
                and subject != p.url.split("/")[-1]
            ):
                continue
            choices.append(
                dict(
                    subject=subject,
                    name=name,
                    token=token,
                    target=f"sandbox-{sandbox.pk}" if sandbox else target,
                    bio=(bio or "")[:1600],
                    handle=handle,
                )
            )
        if not choices:
            raise ValueError()
        grant = dict(
            choices=choices,
            refresh=data.get("refresh_token", ""),
            expires=int(time.time()) + int(data.get("expires_in", 3600)),
        )
        request.session["grant_" + p.nonce] = (
            cipher().encrypt(json.dumps(grant).encode()).decode()
        )
    except (requests.RequestException, KeyError, TypeError, IndexError, ValueError):
        messages.error(
            request,
            "We could not verify the account. Try again with the correct account and allow the requested permissions.",
        )
        return redirect(retry)
    return redirect(f"/confirm/{p.nonce}/")


@login_required
@never_cache
def confirm(request, nonce):
    result = save_connection(request, nonce)
    if isinstance(result, tuple):
        from .setup import first_review

        return first_review(request, *result)
    return result


@transaction.atomic
def save_connection(request, nonce):
    p = pending_for(request, nonce)
    space = Workspace.objects.select_for_update().get(pk=p.space_id)
    p = pending_for(request, nonce)
    session_key = "grant_" + nonce
    try:
        grant = json.loads(
            cipher().decrypt(request.session[session_key].encode(), ttl=600)
        )
    except (InvalidToken, KeyError):
        return redirect(f"/authorize/{nonce}/")
    if not valid(p) or grant["expires"] <= time.time():
        return redirect(f"/authorize/{nonce}/")
    name, _, _, hint, icon = platforms[p.platform]
    if request.method != "POST":
        options = [
            {k: opt[k] for k in ["name", "handle", "bio"]} for opt in grant["choices"]
        ]
        return render(
            request,
            "connect.html",
            dict(
                stage="confirm",
                key=p.platform,
                options=options,
                pending=p,
                brand=p.brand,
                name=name,
                w=space.pk,
                icon=icon,
                hint=hint,
            ),
        )
    if request.POST.get("cancel"):
        request.session.pop(session_key, None)
        p.delete()
        return redirect(f"/{space.pk}/social/")
    index = request.POST.get("choice", "")
    if (
        not index.isascii()
        or not index.isdigit()
        or len(index) > 4
        or int(index) >= len(grant["choices"])
    ):
        return HttpResponseBadRequest("Choose an account.")
    chosen = grant["choices"][int(index)]
    b = p.brand
    if not b and space.brand_set.exists():
        return HttpResponseBadRequest(
            "Profile changed. Start again from Social accounts."
        )
    accounts = Account.objects.filter(brand__space=space)
    if (
        accounts.count() >= limits[space.plan][2]
        and not accounts.filter(
            brand=b, platform=p.platform, subject=chosen["subject"]
        ).exists()
    ):
        messages.error(
            request, "Account limit reached. Disconnect an account or change your plan."
        )
        return redirect(f"/{space.pk}/social/")
    if not b:
        b = space.brand_set.create(
            personal=True,
            name=chosen["name"][:120],
            voice="Conversational and professional",
            languages="English",
            industry=request.POST.get("industry", "").strip()[:120]
            or "Professional development",
            profiles=p.url,
        )
    notes = request.POST.get("notes", "").strip()[:1000]
    if notes or request.POST.get("include_bio"):
        b.knowledge = "\n".join(
            x
            for x in [
                b.knowledge,
                chosen["bio"] if request.POST.get("include_bio") else "",
                notes,
            ]
            if x
        )
        b.save(update_fields=["knowledge"])
    account, created = Account.objects.update_or_create(
        brand=b,
        platform=p.platform,
        subject=chosen["subject"],
        defaults=dict(
            display=(
                name
                + (" test" if chosen["target"].startswith("sandbox-") else "")
                + " · "
                + chosen["name"]
            )[:120],
            profile_url=p.url,
            bio=chosen["bio"],
            token=cipher().encrypt(chosen["token"].encode()),
            refresh=cipher().encrypt(grant["refresh"].encode())
            if grant["refresh"]
            else b"",
            destination=chosen["target"],
            expires=timezone.datetime.fromtimestamp(
                grant["expires"], tz=timezone.get_default_timezone()
            ),
        ),
    )
    space.member_set.filter(user=request.user, role="Owner").update(active_profile=b)
    request.session[f"b{space.pk}"] = b.pk
    space.audit_set.create(
        action=f"Connected {name} for profile {b.pk}", actor=request.user
    )
    request.session.pop(session_key, None)
    p.delete()
    messages.success(request, f"{name} connected. Nothing has been published.")
    if request.POST.get("start") and created:
        return b, account.platform
    return redirect(f"/{space.pk}/social/")


@login_required
@never_cache
def desk(request, w):
    """Compact Orbit window next to an official browser tab. No access to its session."""
    space = get_object_or_404(Workspace, pk=w)
    brand = active(request, space)
    channels = cards(request.user, space, brand)
    approved: list = []
    if brand:
        from django.db.models import F

        approved = list(
            brand.post_set.filter(
                status="Approved",
                approved_by__isnull=False,
                approved_version=F("version"),
            ).order_by("-pk")[:12]
        )
    return render(
        request,
        "desk.html",
        dict(
            title="Browser desk", w=w, brand=brand, channels=channels, approved=approved
        ),
    )


@login_required
@never_cache
@sensitive_post_parameters()
def sandbox_login(request):
    from .models import TikTokSandbox

    memberships = request.user.member_set.filter(role="Owner").select_related("space")
    if not memberships:
        raise PermissionDenied
    if request.method == "POST":
        m = get_object_or_404(memberships, space_id=request.POST.get("space"))
        space = m.space
        saved = TikTokSandbox.objects.filter(owner=request.user, space=space)
        if request.POST.get("remove"):
            saved.delete()
            messages.success(
                request,
                "Test credentials removed. Disconnect any existing account in Social accounts.",
            )
            return redirect(f"/{space.pk}/social/")
        client = request.POST.get("client", "").strip()
        secret = request.POST.get("secret", "").strip()
        if client or secret:
            if not re.fullmatch(r"sb[a-zA-Z0-9_-]{6,100}", client) or not re.fullmatch(
                r"[!-~]{10,256}", secret
            ):
                messages.error(
                    request, "Use the sandbox client key and secret from Orbit Test."
                )
                return redirect(request.path)
            TikTokSandbox.objects.update_or_create(
                owner=request.user,
                space=space,
                defaults=dict(
                    credentials=cipher().encrypt(json.dumps([client, secret]).encode())
                ),
            )
        config = saved.first()
        if config:
            with transaction.atomic():
                Workspace.objects.select_for_update().get(pk=space.pk)
                pending = ConnectionRequest.objects.create(
                    owner=request.user,
                    space=space,
                    brand=active(request, space),
                    platform="tiktok",
                    nonce=secrets.token_urlsafe(32),
                    url="",
                )
            return networks.start(request, pending, sandbox=config)
        messages.error(request, "Add the sandbox keys before connecting.")
    return render(
        request,
        "sandbox.html",
        dict(
            memberships=memberships,
            saved=list(
                TikTokSandbox.objects.filter(owner=request.user).values_list(
                    "space_id", flat=True
                )
            ),
        ),
    )
