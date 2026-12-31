"""Platform-specific setup instructions and first-content handoff."""

import logging
import os

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from django_ratelimit.decorators import ratelimit

from . import networks
from .connections import active, platforms
from .models import Workspace

meta = "https://developers.facebook.com/apps/"
guides = {
    "facebook": (
        meta,
        "Meta",
        "Facebook Page",
        "an image and caption",
        "On Facebook, select your profile photo → See all profiles. Switch to the Page you manage, open the Page and copy its address. For a personal timeline choose Personal profile and share manually.",
        "Sign in to Meta for Developers. If you see Get Started, finish registration first. In My Apps select Create App, name it Orbit and add a contact email. Choose the use case for managing a Page, or open your existing Orbit app.",
        "Add Facebook Login for Business if prompted. In the login settings find Valid OAuth Redirect URIs. Register both Orbit addresses below. Under App Review → Permissions and Features, request the Page permissions listed here.",
        "Open App settings → Basic. Copy App ID and App Secret into the matching production settings below. For testing, use an app role with access to a Page. Complete any required business verification and advanced access review before opening to other users.",
        "Select the Page you manage, allow Page access and publishing, then confirm the Page name in Orbit. If it is missing, check that your Facebook account can create Page content.",
    ),
    "instagram": (
        meta,
        "Meta",
        "Professional account",
        "a vertical reel and caption",
        "Open Instagram → Profile → Share profile → Copy link. Use a Creator or Business account. In the linked Facebook Page settings, open Linked accounts → Instagram and verify the connection.",
        "Open My Apps. Use the same Orbit app as Facebook or select Create App, name it Orbit and enter your contact email. If you see Get Started, finish developer registration first.",
        "Choose the Instagram API with Facebook Login setup. In Facebook Login settings paste both addresses below into Valid OAuth Redirect URIs. Under App Review → Permissions and Features request the Instagram and Page permissions listed here.",
        "In App settings → Basic use App ID and App Secret. Facebook and Instagram share the same keys. Add the tester as an app role for testing and complete required reviews before allowing other users.",
        "Sign in through Facebook, select the linked Page and Instagram account, and approve publishing permissions. If the handle is missing, check that Instagram is professional and linked to the correct Page.",
    ),
    "linkedin": (
        "https://www.linkedin.com/developers/apps",
        "LinkedIn",
        "Personal member",
        "a text post",
        "Open LinkedIn → Me → View Profile. Copy the public profile address containing /in/. Orbit publishes as you. A company Page is only needed by the administrator registering the app.",
        "Sign in, click Create app and enter Orbit, the associated LinkedIn Page, privacy policy URL and logo. Save and arrange verification with the Page administrator. If Orbit already exists, open it under My apps.",
        "Open Products. Request access to both Share on LinkedIn and Sign In with LinkedIn using OpenID Connect. Under Auth → Authorized redirect URLs for your app, click the pencil, add the address below and save.",
        "Under Auth → Application credentials, use Client ID and Client Secret. Set LI_VERSION to a currently supported LinkedIn API version in YYYYMM format. Wait for product access before testing.",
        "Sign in with your member account. Allow profile access and sharing. Check your name in Orbit because LinkedIn may not return the public handle.",
    ),
    "tiktok": (
        "https://developers.tiktok.com/apps/",
        "TikTok",
        "Creator inbox",
        "a vertical video and caption",
        "Open TikTok → Profile → Share profile → Copy link. Use the full tiktok.com/@username address. You finish publishing in your TikTok inbox.",
        "Sign in to TikTok for Developers, open Manage apps → Connect an app and choose Web. Add the Orbit name, icon, website, privacy and terms pages.",
        "Add Login Kit and Content Posting API. Select Upload to TikTok. In Login Kit → Web add the redirect URI below and enable the listed scopes.",
        "Find Client key and Client secret under app credentials. Enter them in the production variables and complete the required TikTok review. Use an authorized test user in sandbox.",
        "Approve video uploads and confirm your display name. After an approved upload, open the TikTok inbox notification, add your caption and finish posting.",
    ),
    "youtube": (
        "https://console.cloud.google.com/apis/credentials",
        "Google Cloud",
        "YouTube channel",
        "a vertical video and caption",
        "In YouTube open Your channel → Share → Copy link. Use the @handle or /channel/ address of the channel you manage.",
        "Sign in, choose or create a Google Cloud project. Go to APIs & Services → Library, find YouTube Data API v3 and choose Enable.",
        "Open Google Auth Platform. Set up Branding, Audience and Data Access using the scopes below. Add a test user if in testing mode. In Clients select Create client → Web application and add the authorized redirect URI.",
        "Save the Client ID and Client secret. Complete OAuth verification and any required YouTube audit. Uploads can remain private until Google approves the project.",
        "Choose the Google account and correct channel, allow access and confirm the channel name in Orbit. If access is blocked during testing, check the test user list.",
    ),
    "x": (
        "https://console.x.com/",
        "X",
        "Personal or professional account",
        "a short text post",
        "Open X → Profile. Copy the x.com/username link. Do not paste an individual post URL.",
        "Sign in to the X developer console and select your project and app. Create an app if needed. Confirm your API plan allows posting and check pricing before enabling paid usage.",
        "In User authentication settings select OAuth 2.0, Read and write, and Web App as a confidential client. Add the callback address below and your website URL.",
        "Under Keys and tokens use the OAuth 2.0 Client ID and Client Secret. The API key and bearer token serve different purposes.",
        "Approve read and write access and confirm the matching username. If posting is unavailable, check API plan access and reconnect after changing permissions.",
    ),
    "pinterest": (
        "https://developers.pinterest.com/apps/",
        "Pinterest",
        "Public board",
        "an image Pin and caption",
        "Copy your Pinterest profile URL, not a Pin. Make sure your account has a public board to receive new Pins.",
        "Sign in to Pinterest Developers with a business account. Go to My apps → Create app. Supply Orbit’s website, description, icon and privacy policy.",
        "Open the app settings. Under Redirect URIs enter the address below and save. Use the listed permissions for reading the account and boards and creating Pins.",
        "Use App ID and App secret. Check trial access restrictions, then request standard access for use by other customers.",
        "Allow access, then choose one public board in Orbit. Private boards won’t be offered. Confirm the destination before preparing a Pin.",
    ),
}


@login_required
@never_cache
def guide(request, w, key):
    if key not in guides:
        raise Http404
    space = get_object_or_404(Workspace, pk=w)
    brand = active(request, space)
    if not request.user.is_staff:
        name, _, _, hint, _ = platforms[key]
        return render(
            request,
            "share_guide.html",
            dict(
                w=w,
                key=key,
                name=name,
                hint=hint,
                brand=brand,
                ready=networks.ready(key),
                output=guides[key][3],
            ),
        )
    name, host, example, _, icon = platforms[key]
    (
        console,
        provider,
        eligibility,
        output,
        find,
        create,
        configure,
        credentials,
        approve,
    ) = guides[key]
    prefix, _, _, scopes = networks.configs[key]
    ready = networks.ready(key)
    saved = (
        space.connectionrequest_set.filter(
            owner=request.user, brand=brand, platform=key
        )
        .exclude(url="")
        .first()
    )
    connected = brand and brand.account_set.filter(platform=key).exists()
    callbacks = [
        networks.callback_url(k)
        for k in (["facebook", "instagram"] if prefix == "META" else [key])
    ]
    variables = [prefix + "_ID", prefix + "_SECRET"]
    if key == "linkedin":
        variables.append("LI_VERSION")
    missing = [v for v in variables + ["PUBLIC_URL", "TOKEN_KEY"] if not os.getenv(v)]
    checked = "check" in request.GET
    title = name + " setup"
    return render(request, "setup.html", locals())


def first_review(request, brand, key):
    from django.utils import timezone

    from .discovery import prepare_review, search
    from .models import Preferences

    query = request.POST.get("topic", "").strip()[:120] or brand.industry
    w = brand.space_id
    try:
        if request.POST.get("daily"):
            Preferences.objects.update_or_create(
                brand=brand,
                defaults=dict(
                    query=query,
                    prepare=True,
                    daily=True,
                    channel=key,
                    last=timezone.localdate(),
                ),
            )
        if search(brand, query) and prepare_review(brand, query, key):
            messages.success(
                request,
                f"{platforms[key][0]} draft ready. Check the source and preview before approving. Nothing was published.",
            )
            return redirect(f"/{w}/review/")
        messages.info(
            request,
            "No fresh headline or render allowance available. Try another topic or draft your own post.",
        )
    except Exception as err:
        logging.getLogger(__name__).warning(
            "First review failed for %s: %s", key, type(err).__name__
        )
        messages.error(
            request,
            "Draft preparation failed. Your account settings are saved. Retry in AI research.",
        )
    return redirect(f"/{w}/research/")


@login_required
@require_POST
@ratelimit(key="user", rate="5/m")
def try_draft(request, w, key):
    if key not in guides:
        raise Http404
    brand = active(request, get_object_or_404(Workspace, pk=w))
    if not brand or str(brand.pk) != request.POST.get("profile"):
        return HttpResponseBadRequest("Active profile changed. Reload setup.")
    return first_review(request, brand, key)
