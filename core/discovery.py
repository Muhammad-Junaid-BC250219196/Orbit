import re
from collections import Counter
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import requests
from defusedxml.ElementTree import fromstring
from django.utils import timezone

from .models import Opportunity


def words(s):
    return {
        w
        for w in re.findall(r"\w+", s.casefold())
        if len(w) > 2
        and w not in {"the", "and", "for", "from", "with", "that", "are", "how", "new"}
    }


def search(brand, query):
    response = requests.get(
        "https://news.google.com/rss/search",
        params={"q": query + " when:7d", "hl": "en-US", "gl": "US", "ceid": "US:en"},
        timeout=12,
    )
    response.raise_for_status()
    now = timezone.now()
    items = []
    terms = words(
        query + " " + brand.industry + " " + brand.products + " " + brand.audience
    )
    counts: Counter[str] = Counter()
    for item in fromstring(response.content[:2000000]).findall("./channel/item")[:80]:
        url = item.findtext("link", "")
        if (
            urlsplit(url).hostname != "news.google.com"
            or not url.startswith("https://")
            or len(url) > 2048
        ):
            continue
        try:
            date = parsedate_to_datetime(item.findtext("pubDate", ""))
        except (ValueError, TypeError):
            continue
        if not date.tzinfo or not 0 <= (now - date).total_seconds() <= 604800:
            continue
        publisher = item.findtext("source", "")
        title = item.findtext("title", "").removesuffix(" - " + publisher).strip()[:400]
        if not title:
            continue
        counts.update(words(title) - terms)
        items.append((title, url, publisher, date))
    ranked = []
    for title, url, publisher, date in items:
        matches = words(title) & terms
        repeat = max([counts[t] for t in words(title) - terms] or [0])
        age = (now - date).days
        score = (
            min(45, 15 * len(matches))
            + max(0, 35 - 5 * age)
            + min(20, 4 * max(0, repeat - 1))
        )
        reason = f"{len(matches)} matching terms · {age} days old · strongest shared keyword in {repeat} headlines"
        ranked.append(
            (
                score,
                title,
                dict(
                    query=query,
                    url=url,
                    publisher=publisher,
                    published=date,
                    reason=reason,
                    score=score,
                ),
            )
        )
    for _, title, values in sorted(ranked, key=lambda row: row[0], reverse=True)[:12]:
        Opportunity.objects.update_or_create(brand=brand, title=title, defaults=values)
    return len(items)


def draft(item):
    b = item.brand
    tag = "".join(re.findall(r"\w+", b.industry))[:40]
    if b.personal:
        return f"One headline on my radar in {b.industry}:\n\n{item.title}\n\nI’m curious how others in the field see this. What would you pay attention to next?\n\nSource: {item.publisher} · {item.url}\n#{tag}"[
            :3000
        ]
    return f"What could this mean for {b.audience}?\n\n{item.title}\n\nWhich part matters most to you?\n\nSource: {item.publisher} · {item.url}\n#{tag}"[
        :3000
    ]


def prepare_review(brand, query, channel=""):
    """Prepare a sourced post in the requested format. Never schedule delivery."""
    from django.db import transaction

    from .media import save
    from .models import Job, Workspace
    from .reels import render

    with transaction.atomic():
        Workspace.objects.select_for_update().get(pk=brand.space_id)
        now = timezone.now()
        text_only = channel in ("linkedin", "x")
        image = channel in ("facebook", "pinterest")
        if not text_only and (
            brand.job_set.filter(
                mime__in=["video/mp4", "image/jpeg"],
                created__gte=now - timezone.timedelta(days=1),
            ).count()
            >= 10
        ):
            return None
        item = (
            brand.opportunity_set.select_for_update()
            .filter(
                query=query,
                selection__isnull=True,
                published__gte=now - timezone.timedelta(days=7),
            )
            .order_by("-score", "-published")
            .first()
        )
        if not item:
            return None
        script = f"{item.title[:190]}\n{item.publisher[:75]} • {item.published.date()}\nWhat does this mean for {brand.audience[:105]}?"
        if brand.personal:
            script = f"{item.title[:190]}\n{item.publisher[:75]} • {item.published.date()}\nHow do you see this shaping {brand.industry}?"
        caption = draft(item)
        if channel == "x":
            caption = f"{item.title[:112]} — {item.publisher[:44]} · {item.published.date()}\nWhat’s your take?"
        elif channel in ("instagram", "pinterest", "youtube", "tiktok"):
            caption = caption.split(item.url)[0].strip() + f" · {item.published.date()}"
            caption = caption[: 800 if channel == "pinterest" else 2200]
        j = None
        if not text_only:
            if image:
                script = item.title[:175]
            j = Job(brand=brand, kind="images" if image else "videos", prompt=script)
            save(j, render(brand.name, script, not image), "jpg" if image else "mp4")
            j.save()
        item.selection = now
        item.save(update_fields=["selection"])
        post = brand.post_set.create(
            text=caption, media=j, status="Review", source=item, channel=channel
        )
        post.revision_set.create(text=post.text)
        brand.space.audit_set.create(action=f"New post #{post.pk} awaiting review")
        return post
