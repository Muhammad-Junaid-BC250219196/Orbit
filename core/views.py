import os

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django_ratelimit.decorators import ratelimit

from . import models as db
from .profiles import BusinessForm, PersonalForm
from .providers import tasks

product = os.getenv("PRODUCT", "Orbit")
nav = {"overview": "Overview", "team": "Team"}


@ratelimit(key="ip", rate="10/m", method="POST")
@transaction.atomic
def register(request):
    from django.conf import settings

    if not settings.LOCAL_SIGNUP and os.getenv("PUBLIC_SIGNUP") != "yes":
        raise PermissionDenied
    form = UserCreationForm(request.POST or None)
    if form.is_valid():
        user = form.save()
        db.Member.objects.create(
            user=user,
            space=db.Workspace.objects.create(name=user.username[:90] + "’s workspace"),
            role="Owner",
        )
        return redirect("/login/")
    return render(request, "auth.html", dict(form=form, signup=True))


@login_required
def home(request):
    member = request.user.member_set.first()
    if not member:
        raise PermissionDenied
    return redirect(f"/{member.space_id}/overview/")


nav.update(brands="Profiles")


nav.update(
    research="AI research", strategy="Marketing strategy", providers="AI providers"
)


nav.update(campaigns="Campaigns", content="Content studio", images="Image studio")


nav.update(videos="Video studio")


nav.update(social="Social accounts")


nav.update(calendar="Content calendar", review="Approval center")


nav.update(analytics="Analytics")


nav.update(clients="Agency / clients", billing="Billing", settings="Settings")


@login_required
@transaction.atomic
def panel(request, w, page):
    member = get_object_or_404(request.user.member_set, space_id=w)
    space = db.Workspace.objects.select_for_update().get(pk=w)
    role = member.role
    owner = role == "Owner"
    edit = role in ["Owner", "Editor"]
    approve = role in ["Owner", "Reviewer"]
    looks = [("aurora", "Aurora"), ("paper", "Ember"), ("tide", "Tide")]
    title = nav.get(page)
    if not title:
        raise PermissionDenied
    spaces = request.user.member_set.all()
    data = request.POST
    action = data.get("action")
    form = None
    rows = []

    from django.utils import timezone

    from .billing import limits

    capacity = limits[space.plan]
    used = (
        db.Job.objects.exclude(mime="image/jpeg")
        .exclude(mime="video/mp4", remote="")
        .filter(
            brand__space=space,
            created__gte=timezone.now().replace(
                day=1, hour=0, minute=0, second=0, microsecond=0
            ),
        )
        .count()
    )
    brands = space.brand_set.all()
    brand = (
        brands.filter(
            pk=member.active_profile_id or request.session.get(f"b{w}")
        ).first()
        or brands.first()
    )
    personal_profile = brands.filter(personal=True).first()
    business_count = brands.filter(personal=False).count()
    can_add_business = business_count < capacity[0]
    choosing = page == "brands" and ("new" in request.GET or not brand)
    mode = (
        request.GET.get("type", "")
        if choosing
        else ("personal" if brand and brand.personal else "business")
    )
    if choosing and request.method == "POST" and not mode:
        mode = "business"
    setting_up = choosing and mode in ["personal", "business"]
    if page == "brands" and edit and (not choosing or setting_up):
        personal_mode = mode == "personal"
        profile_form = PersonalForm if personal_mode else BusinessForm
        initial = {}
        if personal_mode and choosing:
            initial = dict(
                name=request.user.get_full_name() or request.user.username,
                voice="Conversational and professional",
                languages="English",
            )
        form = profile_form(
            data or None, instance=None if choosing else brand, initial=initial
        )
    from .billing import checkout
    from .linkedin import cipher

    if page == "social":
        from .connections import cards

        channels = cards(request.user, space, brand)
        sign_in_available = any(channel["ready"] or channel["sandbox"] for channel in channels)
        connected = brand.account_set.all() if brand else []
        live_platforms = {a.platform for a in connected if not a.destination.startswith("sandbox-")}
        remaining = [c for c in channels if c["ready"] and c["key"] not in live_platforms]
    provider = (
        db.ProviderKey.objects.filter(space=space)
        .values_list("provider", flat=True)
        .first()
    )
    configured = bool(provider or os.getenv("OPENAI_API_KEY")) and not (
        provider == "Groq" and page == "images"
    )
    plans = [
        name
        for name in limits
        if os.getenv("PRICE_" + name.upper())
        and os.getenv("STRIPE_KEY")
        and os.getenv("STRIPE_WEBHOOK_SECRET")
        and os.getenv("PUBLIC_URL")
    ]
    from .connections import platforms

    formats = [(key, v[0]) for key, v in platforms.items()]
    preferences = db.Preferences.objects.filter(brand=brand).first() if brand else None
    topics = (
        brand.opportunity_set.filter(
            published__gte=timezone.now() - timezone.timedelta(days=7)
        ).order_by("-score", "-published")[:12]
        if brand and page == "research"
        else []
    )
    if preferences and page == "research":
        topics = brand.opportunity_set.filter(
            query=preferences.query,
            published__gte=timezone.now() - timezone.timedelta(days=7),
        ).order_by("-score", "-published")[:12]
    studio = brand and page in tasks and not choosing
    jobs = (
        brand.job_set.filter(kind=page).defer("payload").order_by("-pk")[:25]
        if studio
        else []
    )

    posts = brand.post_set.order_by("-pk") if brand else db.Post.objects.none()
    if brand and edit and page in ["campaigns", "content"]:
        model = db.Campaign if page == "campaigns" else db.Post
        collection = model.objects.filter(brand=brand)
        instance = (
            get_object_or_404(collection, pk=request.GET["id"])
            if "id" in request.GET
            else None
        )
        form = forms.modelform_factory(
            model,
            fields=["name"] if page == "campaigns" else ["text", "campaign", "media"],
        )(data or None, instance=instance)
        if page == "content":
            from django.db.models import Q

            form.fields["media"].queryset = brand.job_set.filter(
                Q(approved=True) | Q(pk=instance.media_id if instance else None),
                state="Complete",
                kind__in=["videos", "images"],
            ).defer("payload")
            form.fields["campaign"].queryset = brand.campaign_set.all()
        else:
            rows = collection

    live = os.getenv("LIVE_PUBLISH") == "yes"
    if brand and page == "review":
        posts = posts.filter(status="Review")
    if brand and page == "calendar":
        posts = posts.exclude(status__in=["Draft", "Review"]).order_by("due")
        if owner:
            from .connections import platforms

            sharing_sites = [
                (key, v[0], "https://" + v[1] + "/") for key, v in platforms.items()
            ]
            manual_links = [
                (platforms[row.platform][0], row.url)
                for row in brand.connectionrequest_set.filter(
                    owner=request.user, space=space
                )
                if row.url and row.platform in platforms
            ]

    if brand and page in ["overview", "analytics"]:
        from django.db.models import Count

        counts = {
            row["status"]: row["n"]
            for row in posts.values("status").order_by().annotate(n=Count("id"))
        }
        stats = [
            (x, counts.get(x, 0)) for x in ["Draft", "Review", "Scheduled", "Published"]
        ]
        recent = posts[:6]

    script = request.session.get(f"script{brand.pk}", "") if brand else ""
    portal = (
        owner and space.customer and os.getenv("STRIPE_KEY") and os.getenv("PUBLIC_URL")
    )
    if request.method == "POST":
        from django.http import HttpResponseBadRequest

        for key in ("id", "version", "account", "brand"):
            if key in data and (
                not data[key].isascii()
                or not data[key].isdigit()
                or len(data[key]) > 18
            ):
                return HttpResponseBadRequest("Invalid identifier")
        if (
            action
            in (
                "submit",
                "accept",
                "disconnect",
                "Approve",
                "Reject",
                "Schedule",
                "Cancel",
                "use",
            )
            and "id" not in data
        ):
            return HttpResponseBadRequest()
        if (
            action in ("Approve", "Reject", "Schedule", "Cancel")
            and "version" not in data
        ):
            return HttpResponseBadRequest()
        if action == "Schedule" and "account" not in data:
            return HttpResponseBadRequest()
        if "active_brand" in data and data["active_brand"] != str(
            brand.pk if brand else ""
        ):
            return HttpResponseBadRequest(
                "Active profile changed in another tab. Reload before saving."
            )
        if (
            action == "provider"
            and owner
            and data.get("provider") in ["OpenAI", "Groq"]
            and os.getenv("TOKEN_KEY")
        ):
            raw = data.get("secret", "").strip()
            if len(raw) < 15 or len(raw) > 512:
                return HttpResponseBadRequest("Invalid key length")
            db.ProviderKey.objects.update_or_create(
                space=space,
                defaults=dict(
                    provider=data["provider"], encrypted=cipher().encrypt(raw.encode())
                ),
            )
        elif action == "remove-key" and owner:
            db.ProviderKey.objects.filter(space=space).delete()
        elif (
            action == "checkout"
            and owner
            and data.get("plan") in plans
            and space.plan == "Free"
        ):
            import stripe

            try:
                return redirect(checkout(space, data["plan"]))
            except stripe.StripeError:
                messages.error(request, "Stripe could not start checkout.")
        elif action == "discover" and edit and brand:
            import subprocess
            from xml.etree.ElementTree import ParseError

            import requests

            from .discovery import prepare_review, search

            query = data.get("query", "").strip()[:120] or brand.industry
            channel = data.get("channel", "")
            if channel and channel not in platforms:
                return HttpResponseBadRequest("Unknown platform")
            db.Preferences.objects.update_or_create(
                brand=brand,
                defaults=dict(
                    query=query,
                    daily=bool(data.get("daily")),
                    prepare=bool(data.get("prepare")),
                    channel=channel,
                ),
            )
            try:
                count = search(brand, query)
                if count and data.get("prepare"):
                    if prepare_review(brand, query, channel):
                        messages.info(
                            request,
                            "Your draft is ready. Review the headline and source before approving.",
                        )
                        return redirect(f"/{w}/review/")
                    messages.info(
                        request,
                        "No unused headlines or daily render allowance remaining.",
                    )
                messages.info(
                    request,
                    f"{count} recent results searched."
                    if count
                    else "No recent coverage found. Try a broader niche.",
                )
            except (
                requests.RequestException,
                ValueError,
                ParseError,
                OSError,
                subprocess.SubprocessError,
            ):
                messages.error(request, "News search unavailable. Retry later.")
        elif action in ("topic", "write", "reel") and edit and brand and data.get("id"):
            from .discovery import draft

            topic = get_object_or_404(brand.opportunity_set, pk=data["id"])
            if action == "write" and configured and used < capacity[1]:
                j = brand.job_set.create(
                    kind="content",
                    prompt=f"Write a concise post in {brand.languages} for {brand.audience or 'my professional network'}. Use only this headline as evidence, attribute it and include the source URL. {topic.title} — {topic.publisher} {topic.url}",
                )
                return redirect(f"/{w}/content/")
            if action == "reel":
                request.session[f"script{brand.pk}"] = (
                    topic.title[:190]
                    + "\n"
                    + topic.publisher[:80]
                    + " • "
                    + topic.published.date().isoformat()
                    + "\nWhat is your take?"
                )
                return redirect(f"/{w}/videos/")
            if action == "write":
                messages.error(request, "Configure AI or check quota.")
            else:
                draft_post = brand.post_set.create(text=draft(topic))
                draft_post.revision_set.create(text=draft_post.text)
                return redirect(f"/{w}/content/?id={draft_post.pk}")
        elif action == "render" and edit and brand and page in ("images", "videos"):
            import subprocess

            from .media import save
            from .reels import render as create_card

            script = data.get("script", "").strip()
            if (
                brand.job_set.filter(
                    mime__in=["image/jpeg", "video/mp4"],
                    created__gte=timezone.now() - timezone.timedelta(days=1),
                ).count()
                >= 10
            ):
                messages.error(request, "Daily limit of 10 branded renders reached.")
            else:
                try:
                    movie = page == "videos"
                    payload = create_card(
                        brand.name,
                        script,
                        movie,
                        style=data.get("style", "aurora"),
                        voice=data.get("voice", "off"),
                        effects=data.get("effects") != "off",
                        shape=data.get("shape", "portrait"),
                        recording=request.FILES.get("recording"),
                    )
                    j = db.Job(brand=brand, kind=page, prompt=script)
                    save(j, payload, "mp4" if movie else "jpg")
                    j.save()
                except (ValueError, OSError, subprocess.SubprocessError):
                    messages.error(
                        request,
                        "Render failed. Try shorter captions, up to six scenes and under 60 seconds of speech. For a recording use 1.5 seconds per scene minimum and 45 seconds total maximum.",
                    )
        elif action == "switch":
            member.active_profile = get_object_or_404(brands, pk=data.get("brand"))
            member.save(update_fields=["active_profile"])
            request.session[f"b{w}"] = member.active_profile_id
            return redirect(f"/{w}/overview/")
        elif action == "save" and form is not None and edit:
            if not form.is_valid():
                return render(
                    request,
                    "panel.html",
                    {**locals(), "nav": nav.items(), "product": product},
                )
            obj = form.save(commit=False)
            if page != "brands":
                obj.brand = brand
                if page == "content":
                    if obj.status in (
                        "Published",
                        "Submitted",
                        "Sending",
                        "Check delivery",
                    ):
                        raise PermissionDenied
                    obj.version += 1
                    obj.due = None
                    obj.account = None
                    obj.approved_by = None
                    obj.approved_version = None
                    obj.status = "Draft"
                obj.save()
                if page == "content":
                    obj.revision_set.create(text=obj.text)
                return redirect(request.path)
            if choosing and personal_mode and personal_profile:
                messages.error(
                    request, "A personal profile already exists. Select it in Profiles."
                )
                return redirect(f"/{w}/brands/")
            if choosing and not personal_mode and not can_add_business:
                messages.error(request, "Business profile limit reached.")
                return redirect(f"/{w}/brands/")
            obj.space = space
            obj.personal = personal_mode
            obj.save()
            if not brand and owner:
                db.ConnectionRequest.objects.filter(
                    owner=request.user, space=space, brand=None
                ).update(brand=obj)
            member.active_profile = obj
            member.save(update_fields=["active_profile"])
            request.session[f"b{w}"] = obj.pk
            messages.success(
                request,
                "Personal profile saved."
                if obj.personal
                else "Business profile saved.",
            )
            return redirect(f"/{w}/overview/" if choosing else request.path)

        elif action == "use" and brand and edit and page in ("content", "brands"):
            j = get_object_or_404(
                brand.job_set, pk=data["id"], kind=page, state="Complete"
            )
            if page == "brands":
                brand.knowledge = j.result
                brand.save()
            elif len(j.result) <= 3000:
                draft = brand.post_set.create(text=j.result)
                draft.revision_set.create(text=j.result)
            else:
                messages.error(
                    request, "Shorten the response to 3000 characters first."
                )
        elif action == "generate" and studio and edit and configured:
            if used >= capacity[1]:
                messages.error(request, "Monthly generation limit reached.")
                return redirect(request.path)
            brand.job_set.create(
                kind=page,
                prompt=data.get("prompt", "")[:6000],
                remote="script"
                if page == "videos"
                and (data.get("mode") != "cinematic" or provider == "Groq")
                else "",
            )
        elif action == "accept" and approve and studio:
            j = get_object_or_404(
                brand.job_set, pk=data["id"], kind=page, state="Complete"
            )
            j.approved = True
            j.save()
        elif action == "copy" and brand and edit and data.get("id"):
            original = get_object_or_404(brand.post_set, pk=data["id"])
            copy = brand.post_set.create(
                text=original.text,
                campaign=original.campaign,
                media=original.media
                if original.media_id and original.media.approved
                else None,
            )
            copy.revision_set.create(text=copy.text)
            return redirect(f"/{w}/content/?id={copy.pk}")
        elif action == "submit" and brand and edit:
            brand.post_set.filter(pk=data["id"], status="Draft").update(status="Review")

        elif action == "disconnect" and owner and brand:
            brand.account_set.filter(pk=data["id"]).delete()

        elif (
            action in ["Approve", "Reject", "Schedule", "Cancel"] and approve and brand
        ):
            from django.utils import timezone

            p = get_object_or_404(posts, pk=data["id"], version=data["version"])
            if action in ["Approve", "Reject"] and p.status == "Review":
                p.approved_by = request.user if action == "Approve" else None
                if p.media_id and action == "Approve":
                    if p.media.brand_id != brand.pk:
                        raise PermissionDenied
                    p.media.approved = True
                    p.media.save(update_fields=["approved"])
                p.status = "Approved" if action == "Approve" else "Draft"
            elif action == "Schedule" and p.status == "Approved":
                from django.utils.dateparse import parse_datetime

                try:
                    due = parse_datetime(data.get("due", ""))
                except ValueError:
                    due = None
                if (
                    not due
                    or due.tzinfo
                    or due.replace(tzinfo=timezone.get_current_timezone())
                    <= timezone.now()
                ):
                    messages.error(request, "Choose a future UTC time.")
                    return redirect(request.path)
                from .delivery import validate

                if not owner or not p.approved_by_id or p.approved_version != p.version:
                    raise PermissionDenied
                p.account = get_object_or_404(brand.account_set, pk=data["account"])
                problem = validate(p, p.account)
                if problem:
                    messages.error(request, problem)
                    return redirect(request.path)
                p.due = timezone.make_aware(due)
                p.status = "Scheduled"
            elif action == "Cancel" and p.status in ["Scheduled", "Reconnect required"]:
                p.status = "Approved"
                p.due = None
            else:
                raise PermissionDenied
            p.version += 1
            p.approved_version = p.version if p.approved_by_id else None
            p.save()
            action += f" post {p.pk}"

        elif action == "refresh" and brand:
            return redirect(request.path)

        elif action == "portal" and portal:
            import stripe

            try:
                return redirect(
                    stripe.billing_portal.Session.create(
                        customer=space.customer,
                        api_key=os.environ["STRIPE_KEY"],
                        return_url=os.environ["PUBLIC_URL"] + request.path,
                    ).url
                )
            except stripe.StripeError:
                messages.error(request, "Billing portal unavailable.")
        elif (
            action == "client"
            and owner
            and space.plan in ("Agency", "Enterprise")
            and not space.agency_id
            and data.get("name", "").strip()
        ):
            space.workspace_set.create(
                name=data["name"][:120], agency=space
            ).member_set.create(user=request.user, role="Owner")
        elif (
            action == "member"
            and owner
            and data.get("role") in ("Editor", "Reviewer", "Viewer")
        ):
            user = db.User.objects.filter(username=data.get("username")).first()
            if (
                user
                and user != request.user
                and not space.member_set.filter(user=user, role="Owner").exists()
            ):
                if data.get("remove"):
                    space.member_set.filter(user=user).delete()
                else:
                    space.member_set.update_or_create(
                        user=user, defaults=dict(role=data["role"])
                    )
            else:
                messages.error(request, "Choose an existing non-owner username.")
        elif action == "pause" and owner:
            space.paused = not space.paused
            space.save()
        else:
            raise PermissionDenied
        db.Audit.objects.create(space=space, actor=request.user, action=action)
        return redirect(request.path)
    return render(
        request, "panel.html", {**locals(), "nav": nav.items(), "product": product}
    )


@login_required
def download(request, pk):
    from django.http import FileResponse

    j = get_object_or_404(
        db.Job, pk=pk, brand__space__member__user=request.user, state="Complete"
    )
    if j.payload:
        from .runner import response

        return response(j, "download" in request.GET)
    if not j.asset:
        raise PermissionDenied
    return FileResponse(j.asset.open(), as_attachment="download" in request.GET)


def health(request):
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"ok": True})


@login_required
def profiles(request):
    membership = request.user.member_set.order_by("pk").first()
    if not membership:
        raise PermissionDenied
    return redirect(f"/{membership.space_id}/brands/")
