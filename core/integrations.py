import json
import os

from cryptography.fernet import InvalidToken
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters

from .linkedin import cipher
from .models import SocialClient


def credentials(prefix, stored=None):
    if stored is None:
        stored = SocialClient.objects.filter(pk=prefix).first()
    if stored:
        try:
            return json.loads(cipher().decrypt(bytes(stored.credentials)))
        except (InvalidToken, KeyError, ValueError):
            return ["", "", ""]
    return [
        os.getenv(prefix + "_ID", ""),
        os.getenv(prefix + "_SECRET", ""),
        os.getenv("LI_VERSION", ""),
    ]


@sensitive_post_parameters()
@login_required
@never_cache
def integrations(request):
    from .connections import platforms
    from .networks import callback_url, configs, ready
    from .setup import guides

    if not request.user.is_superuser:
        raise PermissionDenied
    groups: dict[str, list[str]] = {}
    for key, (prefix, *_) in configs.items():
        groups.setdefault(prefix, []).append(key)
    if request.method == "POST":
        prefix = request.POST.get("provider", "")
        if prefix not in groups:
            raise PermissionDenied
        if request.POST.get("remove") == "yes":
            SocialClient.objects.filter(pk=prefix).delete()
            messages.success(
                request, "Saved override removed. Any server settings now apply."
            )
        else:
            client, secret, version = [
                request.POST.get(field, "").strip()
                for field in ("client", "secret", "version")
            ]
            if (
                not client
                or not secret
                or max(len(client), len(secret)) > 1024
                or (
                    prefix == "LI"
                    and not (
                        version.isascii() and version.isdigit() and len(version) == 6
                    )
                )
            ):
                messages.error(
                    request,
                    "Enter both keys and, for LinkedIn, a six-digit API version.",
                )
            elif not os.getenv("TOKEN_KEY") or not os.getenv("PUBLIC_URL"):
                messages.error(
                    request, "Configure TOKEN_KEY and PUBLIC_URL on the server first."
                )
            else:
                payload = cipher().encrypt(
                    json.dumps([client, secret, version[:6]]).encode()
                )
                SocialClient.objects.update_or_create(
                    prefix=prefix, defaults={"credentials": payload}
                )
                messages.success(
                    request,
                    "Saved. Test Connect with a permitted account to verify access.",
                )
        return redirect("/integrations/")
    rows = []
    for prefix, keys in groups.items():
        rows.append(
            dict(
                prefix=prefix,
                name=" + ".join(platforms[k][0] for k in keys),
                console=guides[keys[0]][0],
                addresses=[callback_url(k) for k in keys],
                scopes=[configs[k][3] for k in keys],
                configured=ready(keys[0]),
                override=SocialClient.objects.filter(pk=prefix).exists(),
            )
        )
    return render(request, "integrations.html", dict(rows=rows))
