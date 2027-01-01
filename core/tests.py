from django.test import TestCase

from . import models as d


class Flow(TestCase):
    def setUp(self):
        self.u = d.User.objects.create_user("sam")
        self.client.force_login(self.u)
        self.s = d.Workspace.objects.create(name="studio")
        self.m = d.Member.objects.create(space=self.s, user=self.u, role="Owner")

    def url(self, p):
        return f"/{self.s.pk}/{p}/"

    def test_access(self):
        self.assertEqual(self.client.get(self.url("overview")).status_code, 200)
        self.assertEqual(self.client.get("/999/team/").status_code, 404)
        self.m.role = "Viewer"
        self.m.save()
        self.assertEqual(
            self.client.post(self.url("overview"), dict(action="pause")).status_code,
            403,
        )
        self.client.logout()
        self.assertEqual(self.client.get("/dashboard/").status_code, 302)

    def test_brand(self):
        self.client.post(
            self.url("brands"),
            dict(
                action="save",
                **{
                    k: "test"
                    for k in [
                        "name",
                        "industry",
                        "products",
                        "audience",
                        "markets",
                        "voice",
                        "languages",
                        "objectives",
                    ]
                },
            ),
        )
        self.assertEqual(self.s.brand_set.count(), 1)

    def test_sources(self):
        from unittest.mock import patch

        from .providers import run

        self.test_brand()
        j = self.s.brand_set.first().job_set.create(kind="research")
        with patch("core.providers.call") as call:
            part: dict = dict(type="output_text", text="topic", annotations=[])
            call.return_value.json.return_value = dict(
                status="completed", output=[dict(type="message", content=[part])]
            )
            with self.assertRaises(ValueError):
                run(j)
            part["annotations"].append(
                dict(type="url_citation", title="test", url="https://example.org")
            )
            run(j)
            self.assertEqual(j.state, "Complete")

    def test_image(self):
        from unittest.mock import Mock, patch

        from .media import generate

        with patch("core.media.save") as save:
            api = Mock()
            api.return_value.json.return_value = {"data": [{"b64_json": "YQ=="}]}
            j = Mock(prompt="art")
            j.brand.visual_guidelines = "minimal"
            generate(j, api)
            save.assert_called_once_with(j, b"a", "png")

    def test_video(self):
        from unittest.mock import Mock, patch

        from .media import video

        self.test_brand()
        with patch.dict("os.environ", OPENAI_API_KEY="fixture"):
            self.client.post(
                self.url("videos"),
                dict(action="generate", prompt="test", mode="cinematic"),
            )
        j = d.Job.objects.get()
        api = Mock()
        api.return_value.json.return_value = dict(id="v", status="queued")
        video(j, api)
        self.assertEqual(j.state, "Polling")
        self.assertFalse(j.asset)

    def test_state(self):
        self.assertEqual(
            self.client.get("/oauth/linkedin/?state=bad&code=fake").status_code, 400
        )

    def test_publish(self):
        from unittest.mock import patch

        from django.utils import timezone

        from .publishing import publish

        self.test_brand()
        a = self.s.brand_set.first().account_set.create(
            subject="a", token=b"", expires=timezone.now() + timezone.timedelta(days=1)
        )
        self.client.post(self.url("content"), dict(action="save", text="hello"))
        p = d.Post.objects.get()
        self.client.post(self.url("content"), dict(action="submit", id=p.pk))
        self.client.post(self.url("review"), dict(action="Approve", id=p.pk, version=1))
        self.client.post(
            self.url("calendar"),
            dict(
                action="Schedule",
                id=p.pk,
                version=2,
                account=a.pk,
                due="2099-01-01T12:00",
            ),
        )
        p.refresh_from_db()
        self.assertEqual(p.status, "Scheduled")
        p.due = timezone.now()
        p.save()
        with (
            patch.dict("os.environ", LIVE_PUBLISH="yes", LI_VERSION="test"),
            patch("core.publishing.send", return_value="urn") as send,
        ):
            publish()
            send.assert_not_called()
            self.s.paused = False
            self.s.save()
            publish()
            publish()
            send.assert_called_once()

    def test_reports(self):
        self.test_brand()
        self.assertContains(
            self.client.get(self.url("analytics")), "engagement unavailable"
        )

    def test_billing(self):
        from unittest.mock import patch

        with patch.dict("os.environ", STRIPE_WEBHOOK_SECRET="test"):
            self.assertEqual(
                self.client.post(
                    "/stripe/", {}, content_type="application/json"
                ).status_code,
                400,
            )
        self.test_brand()
        self.client.post(
            self.url("brands") + "?new",
            dict(
                action="save",
                **{
                    k: "two"
                    for k in [
                        "name",
                        "industry",
                        "products",
                        "audience",
                        "markets",
                        "voice",
                        "languages",
                        "objectives",
                    ]
                },
            ),
        )
        self.assertEqual(d.Brand.objects.count(), 1)

    def test_pages(self):
        from .views import nav

        self.test_brand()
        for page in nav:
            self.assertEqual(self.client.get(self.url(page)).status_code, 200)

    def test_worker_command(self):
        from unittest.mock import patch

        from django.core.management import call_command

        self.test_brand()
        j = d.Job.objects.create(kind="content", brand=d.Brand.objects.get())
        with patch("core.providers.call") as call:
            call.return_value.json.return_value = dict(
                status="completed",
                output=[
                    dict(
                        type="message", content=[dict(type="output_text", text="copy")]
                    )
                ],
            )
            call_command("worker")
        j.refresh_from_db()
        self.assertEqual(j.state, "Complete")
        self.client.post(self.url("content"), dict(action="use", id=j.pk))
        self.assertEqual(d.Post.objects.get().text, "copy")

    def test_signup(self):
        import secrets

        self.client.logout()
        password = secrets.token_urlsafe()
        self.client.post(
            "/register/",
            dict(username="newuser", password1=password, password2=password),
        )
        self.assertTrue(self.client.login(username="newuser", password=password))
        self.assertEqual(self.client.get(self.url("overview")).status_code, 404)
        self.assertEqual(self.client.get("/", follow=True).status_code, 200)

    def test_signed_subscription(self):
        import hmac
        import json
        import time
        from unittest.mock import patch

        self.s.customer = "cus_test"
        self.s.save()
        t = int(time.time())
        body = json.dumps(
            dict(
                id="evt_test",
                object="event",
                type="customer.subscription.updated",
                created=t,
                data=dict(
                    object=dict(
                        object="subscription",
                        customer="cus_test",
                        status="active",
                        items=dict(
                            object="list", data=[dict(price=dict(id="price_test"))]
                        ),
                    )
                ),
            )
        )
        sig = hmac.digest(b"fixture", f"{t}.{body}".encode(), "sha256").hex()
        with patch.dict(
            "os.environ", STRIPE_WEBHOOK_SECRET="fixture", PRICE_PRO="price_test"
        ):
            for _ in range(2):
                self.assertEqual(
                    self.client.post(
                        "/stripe/",
                        body,
                        content_type="application/json",
                        HTTP_STRIPE_SIGNATURE=f"t={t},v1={sig}",
                    ).status_code,
                    200,
                )
        self.s.refresh_from_db()
        self.assertEqual(self.s.plan, "Pro")
        self.assertEqual(self.s.event_set.count(), 1)

    def test_client_roles(self):
        self.s.plan = "Agency"
        self.s.save()
        self.client.post(self.url("clients"), dict(action="client", name="client"))
        child = self.s.workspace_set.get()
        viewer = d.User.objects.create_user("reader")
        self.client.post(
            f"/{child.pk}/team/",
            dict(action="member", username="reader", role="Viewer"),
        )
        self.client.force_login(viewer)
        self.assertEqual(self.client.get(f"/{child.pk}/overview/").status_code, 200)
        self.assertEqual(self.client.get(self.url("overview")).status_code, 404)
        self.assertEqual(
            self.client.post(
                f"/{child.pk}/team/",
                dict(action="member", username="reader", role="Editor"),
            ).status_code,
            403,
        )

    def test_vercel_https(self):
        from django.test import override_settings

        host = "orbit-solutions-sigma.vercel.app"
        with override_settings(
            ALLOWED_HOSTS=[host],
            SECURE_SSL_REDIRECT=True,
            SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
        ):
            headers = dict(HTTP_HOST=host, HTTP_X_FORWARDED_PROTO="https")
            self.assertEqual(self.client.get("/login/", **headers).status_code, 200)
            self.assertEqual(
                self.client.get("/api/v1/health/", **headers).status_code, 200
            )
            self.assertEqual(
                self.client.get(
                    "/login/", HTTP_HOST="untrusted.example", secure=True
                ).status_code,
                400,
            )

    def test_real_render_and_review(self):
        self.test_brand()
        self.assertContains(self.client.get(self.url("videos")), "Preview voice")
        self.assertContains(self.client.get(self.url("videos")), "Record voice")
        self.client.post(
            self.url("videos"), dict(action="render", script="Welcome\nSecond scene")
        )
        j = d.Job.objects.get()
        self.assertIn(b"ftyp", bytes(j.payload)[:20])
        self.assertIn(b"mp4a", bytes(j.payload))
        self.assertEqual(self.client.get(f"/media/{j.pk}/").status_code, 200)
        self.client.post(
            self.url("content"), dict(action="save", text="unapproved", media=j.pk)
        )
        self.assertFalse(d.Post.objects.exists())
        self.client.post(self.url("videos"), dict(action="accept", id=j.pk))
        self.client.post(
            self.url("content"), dict(action="save", text="caption", media=j.pk)
        )
        p = d.Post.objects.get()
        self.client.post(self.url("content"), dict(action="submit", id=p.pk))
        self.client.post(
            self.url("review"), dict(action="Approve", id=p.pk, version=p.version)
        )
        p.refresh_from_db()
        self.assertEqual(p.approved_by, self.u)
        self.client.post(
            self.url("content") + f"?id={p.pk}", dict(action="save", text="changed")
        )
        p.refresh_from_db()
        self.assertIsNone(p.approved_version)
        self.assertEqual(p.status, "Draft")
        self.client.force_login(d.User.objects.create_user("outsider"))
        self.assertEqual(self.client.get(f"/media/{j.pk}/").status_code, 404)

    def test_current_news(self):
        from email.utils import formatdate
        from unittest.mock import patch

        self.test_brand()
        with patch("core.discovery.requests.get") as get:
            get.return_value.content = f"<rss><channel><item><title>Test industry - Newsroom</title><source>Newsroom</source><pubDate>{formatdate(usegmt=True)}</pubDate><link>https://news.google.com/rss/articles/test</link></item></channel></rss>".encode()
            for _ in range(2):
                self.client.post(
                    self.url("research"), dict(action="discover", query="industry")
                )
        topic = d.Opportunity.objects.get()
        self.client.post(self.url("research"), dict(action="topic", id=topic.pk))
        self.assertIn(topic.url, d.Post.objects.get().text)
        self.assertEqual(self.client.get("/api/v1/cron/").status_code, 403)

    def test_networks(self):
        from .networks import configs

        for network in configs:
            self.assertEqual(
                self.client.get(f"/oauth/{network}/?state=bad&code=bad").status_code,
                400,
            )

    def test_reject_missing_approval(self):
        from unittest.mock import patch

        from django.utils import timezone

        from .publishing import publish

        self.test_brand()
        self.s.paused = False
        self.s.save()
        post = d.Post.objects.create(
            brand=d.Brand.objects.get(),
            text="blocked",
            due=timezone.now(),
            status="Scheduled",
        )
        with (
            patch.dict("os.environ", LIVE_PUBLISH="yes"),
            patch("core.publishing.send") as send,
        ):
            publish()
            send.assert_not_called()
        post.refresh_from_db()
        self.assertEqual(post.status, "Review")

    def test_daily_review(self):
        from unittest.mock import patch

        from django.utils import timezone

        self.test_brand()
        b = d.Brand.objects.get()
        d.Preferences.objects.create(brand=b, query="test", daily=True, prepare=True)
        d.Opportunity.objects.create(
            brand=b,
            query="test",
            title="Test headline",
            publisher="Journal",
            url="https://example.com",
            published=timezone.now(),
            score=50,
        )
        with (
            patch.dict("os.environ", CRON_SECRET="fixture"),
            patch("core.runner.search", return_value=1),
        ):
            for _ in range(2):
                self.assertEqual(
                    self.client.get(
                        "/api/v1/cron/", HTTP_AUTHORIZATION="Bearer fixture"
                    ).status_code,
                    200,
                )
        post = d.Post.objects.get()
        self.assertEqual(post.status, "Review")
        self.assertFalse(post.media.approved)
        self.assertIsNone(post.account)
        self.assertIsNone(post.approved_by)

    def test_groq_reel(self):
        from unittest.mock import patch

        from cryptography.fernet import Fernet

        from .runner import execute

        self.test_brand()
        with (
            patch.dict("os.environ", TOKEN_KEY=Fernet.generate_key().decode()),
            patch("core.providers.requests.post") as call,
        ):
            self.client.post(
                self.url("providers"),
                dict(
                    action="provider", provider="Groq", secret="sample-provider-fixture"
                ),
            )
            self.assertNotIn(
                b"sample-provider-fixture", bytes(d.ProviderKey.objects.get().encrypted)
            )
            call.return_value.json.return_value = {
                "choices": [{"message": {"content": "First scene\nSecond scene"}}]
            }
            self.client.post(self.url("videos"), dict(action="generate", prompt="test"))
            j = d.Job.objects.get()
            execute(j)
            j.refresh_from_db()
            self.assertEqual(j.mime, "video/mp4")
            self.assertFalse(j.approved)

    def test_checkout(self):
        from unittest.mock import patch

        with (
            patch.dict(
                "os.environ",
                STRIPE_KEY="test",
                PRICE_PRO="price_test",
                PUBLIC_URL="https://example.com",
                STRIPE_WEBHOOK_SECRET="test",
            ),
            patch("stripe.Customer.create") as customer,
            patch("stripe.checkout.Session.create") as checkout,
        ):
            customer.return_value.id = "cus_fixture"
            checkout.return_value.url = "https://checkout.stripe.com/example"
            response = self.client.post(
                self.url("billing"), dict(action="checkout", plan="Pro")
            )
            self.assertEqual(response.url, checkout.return_value.url)
            self.s.refresh_from_db()
            self.assertEqual(self.s.plan, "Free")

    def test_personal_onboarding(self):
        start = self.client.get(self.url("overview"))
        self.assertContains(start, "Post as myself")
        self.assertContains(start, "Post for a business")
        path = self.url("brands") + "?new&type=personal"
        form = self.client.get(path)
        self.assertNotContains(form, "Business name")
        self.assertNotContains(form, "competitors")
        self.client.post(path, dict(action="save", name="Sam"))
        self.assertFalse(d.Brand.objects.exists())
        response = self.client.post(
            path, dict(action="save", name="Sam", industry="UX design"), follow=True
        )
        self.assertContains(response, "Sam · Personal")
        self.assertNotContains(response, "Add brand")
        b = d.Brand.objects.get()
        self.assertTrue(b.personal)
        self.assertEqual(b.products, "")
        self.assertContains(self.client.get(self.url("social")), "Choose a network")
        self.client.post(
            self.url("content"), dict(action="save", text="My design tips")
        )
        self.assertEqual(b.post_set.get().text, "My design tips")
        self.client.post(path, dict(action="save", name="Sam2", industry="Marketing"))
        self.assertEqual(self.s.brand_set.count(), 1)

    def test_switching_preserves_business(self):
        from django.utils import timezone

        self.test_brand()
        company = d.Brand.objects.get()
        company.account_set.create(
            subject="company",
            display="Corporate social",
            expires=timezone.now(),
            token=b"",
        )
        company.post_set.create(text="Business only")
        self.client.post(
            self.url("brands") + "?new&type=personal",
            dict(action="save", name="Sam", industry="Design"),
        )
        personal = d.Brand.objects.get(personal=True)
        self.client.logout()
        self.client.force_login(self.u)
        self.assertContains(self.client.get(self.url("overview")), "Sam · Personal")
        self.assertNotContains(self.client.get(self.url("social")), "Corporate social")
        self.assertNotContains(self.client.get(self.url("content")), "Business only")
        self.client.post(self.url("overview"), dict(action="switch", brand=company.pk))
        stale = self.client.post(
            self.url("content"),
            dict(action="save", active_brand=personal.pk, text="stale"),
        )
        self.assertEqual(stale.status_code, 400)
        self.assertContains(self.client.get(self.url("content")), "Business only")
        self.assertEqual(company.post_set.count(), 1)

    def test_personal_writing(self):
        from unittest.mock import patch

        from .discovery import draft
        from .providers import run

        self.client.post(
            self.url("brands") + "?new&type=personal",
            dict(action="save", name="Sam", industry="Design"),
        )
        b = d.Brand.objects.get()
        item = d.Opportunity(
            brand=b, title="Design news", url="https://example.org", publisher="Journal"
        )
        self.assertIn("my radar", draft(item))
        with patch("core.providers.call") as call:
            call.return_value.json.return_value = dict(
                status="completed",
                output=[
                    dict(
                        type="message",
                        content=[dict(type="output_text", text="My perspective")],
                    )
                ],
            )
            run(b.job_set.create(kind="content"))
            self.assertIn(
                "first person singular", call.call_args.args[1]["instructions"]
            )

    def test_connect_without_setup(self):
        from unittest.mock import patch

        from .connections import platforms

        page = self.client.get("/connect/", follow=True)
        self.assertNotContains(page, "Complete setup")
        for key, (name, host, example, _, _) in platforms.items():
            self.assertContains(page, name)
            with patch("core.networks.ready", return_value=False):
                r = self.client.post(
                    f"/connect/{self.s.pk}/{key}/",
                    {"url": host + "/" + example, "kind": "page"},
                    follow=True,
                )
                self.assertContains(r, "URL saved · Not connected")
        self.assertEqual(d.ConnectionRequest.objects.count(), 7)
        self.assertFalse(d.Account.objects.exists())
        self.assertFalse(d.Brand.objects.exists())

    def test_connection_restrictions(self):
        path = f"/connect/{self.s.pk}/instagram/"
        for url in [
            "https://instagram.com.evil.example/abc",
            "https://instagram.com/p/123/",
            "https://instagram.com@invalid.example/test",
            "https://www.instagram.com/reels/",
        ]:
            self.assertContains(
                self.client.post(path, {"url": url}), "Enter the Instagram profile URL"
            )
        self.assertFalse(d.ConnectionRequest.objects.exists())
        link = self.client.post(
            path, {"url": "https://www.instagram.com/person/?utm_source=share"}
        ).url
        self.assertEqual(
            d.ConnectionRequest.objects.get().url, "https://instagram.com/person"
        )
        outsider = d.User.objects.create_user("other")
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(link).status_code, 404)
        self.client.force_login(self.u)
        self.m.role = "Editor"
        self.m.save()
        self.assertEqual(self.client.get(link).status_code, 404)
        self.assertEqual(
            self.client.post(path, {"url": "instagram.com/person"}).status_code, 404
        )

    def test_connect_profile_confirmation(self):
        from unittest.mock import patch
        from urllib.parse import parse_qs, urlsplit

        from cryptography.fernet import Fernet

        with (
            patch.dict(
                "os.environ",
                TOKEN_KEY=Fernet.generate_key().decode(),
                META_ID="fixture",
                META_SECRET="fixture",
                PUBLIC_URL="https://testserver",
            ),
            patch("core.networks.exchange") as exchange,
            patch("core.networks.read") as read,
        ):
            link = self.client.post(
                f"/connect/{self.s.pk}/instagram/", {"url": "instagram.com/creator"}
            ).url
            self.assertContains(self.client.get(link), "Copy link")
            r = self.client.post(link)
            self.assertEqual(urlsplit(r.url).hostname, "www.facebook.com")
            state = parse_qs(urlsplit(r.url).query)["state"][0]
            exchange.return_value = {"access_token": "private-fixture"}
            read.return_value = {
                "data": [
                    {
                        "id": str(i),
                        "name": "Test",
                        "access_token": "secret-page",
                        "instagram_business_account": {
                            "id": str(i),
                            "username": n,
                            "biography": "My public bio",
                        },
                    }
                    for i, n in enumerate(["other", "creator"])
                ]
            }
            callback = "/oauth/instagram/?state=" + state + "&code=fixture"
            confirm = self.client.get(callback).url
            self.assertEqual(self.client.get(callback).status_code, 400)
            page = self.client.get(confirm)
            self.assertContains(page, "My public bio")
            self.assertNotContains(page, "secret-page")
            self.assertNotContains(page, "other")
            self.assertFalse(d.Account.objects.exists())
            self.client.post(
                confirm,
                dict(
                    choice=0,
                    notes="Write concisely",
                    include_bio="on",
                    industry="Software",
                ),
            )
            a = d.Account.objects.get()
            self.assertEqual(a.subject, "1")
            self.assertNotEqual(bytes(a.token), b"secret-page")
            self.assertTrue(a.brand.personal)
            self.assertIn("My public bio", a.brand.knowledge)
            self.assertEqual(self.client.get(link).status_code, 404)
            self.assertFalse(d.Post.objects.exists())

    def test_connect_browser_csrf(self):
        from unittest.mock import patch

        from django.test import Client, override_settings

        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.u)
        host = "orbit-solutions-sigma.vercel.app"
        origin = "https://" + host
        with (
            override_settings(ALLOWED_HOSTS=[host]),
            patch("core.networks.ready", return_value=False),
        ):
            from .connections import platforms

            for key, (_, domain, example, _, _) in platforms.items():
                path = f"/connect/{self.s.pk}/{key}/"
                page = browser.get(path, secure=True, HTTP_HOST=host)
                self.assertContains(page, 'name="referrer" content="same-origin"')
                data = {"url": domain + "/" + example}
                headers = dict(secure=True, HTTP_HOST=host, HTTP_ORIGIN=origin)
                self.assertEqual(browser.post(path, data, **headers).status_code, 403)
                data["csrfmiddlewaretoken"] = browser.cookies["csrftoken"].value
                self.assertEqual(
                    browser.post(
                        path, data, secure=True, HTTP_HOST=host, HTTP_ORIGIN="null"
                    ).status_code,
                    403,
                )
                self.assertEqual(
                    browser.post(
                        path,
                        data,
                        secure=True,
                        HTTP_HOST=host,
                        HTTP_ORIGIN="https://example.org",
                    ).status_code,
                    403,
                )
                headers["HTTP_REFERER"] = origin + path
                result = browser.post(path, data, **headers)
                self.assertEqual(result.status_code, 302)
                self.assertTrue(result.url.startswith("/authorize/"))

    def test_facebook_numeric_profile(self):
        from .connections import normalize

        canonical = "https://facebook.com/profile.php?id=123456789012345"
        self.assertEqual(
            normalize(
                "facebook",
                "https://www.facebook.com/profile.php?id=123456789012345&ref=sharing",
            ),
            canonical,
        )
        self.assertEqual(
            normalize("facebook", "m.facebook.com/people/Test-User/123456789012345/"),
            canonical,
        )
        for url in [
            "facebook.com/profile.php",
            "facebook.com/profile.php?id=abc",
            "facebook.com/profile.php?id=1&id=2",
            "facebook.com.evil.example/profile.php?id=123",
        ]:
            with self.assertRaises(ValueError):
                normalize("facebook", url)

    def test_personal_facebook_manual_flow(self):
        from unittest.mock import patch

        with patch("core.networks.ready", return_value=True):
            path = f"/connect/{self.s.pk}/facebook/"
            result = self.client.post(
                path,
                dict(kind="personal", url="www.facebook.com/profile.php?id=12345"),
                follow=True,
            )
            self.assertContains(result, "Personal profile saved")
            self.assertNotContains(result, "Authorize with Facebook")
            self.assertFalse(d.Account.objects.exists())
        self.client.post(
            self.url("brands") + "?new&type=personal",
            dict(action="save", name="Sam", industry="Design"),
        )
        b = d.Brand.objects.get()
        self.assertEqual(d.ConnectionRequest.objects.get().brand, b)
        p = b.post_set.create(text="My caption", status="Review")
        self.assertNotContains(self.client.get(self.url("review")), "Copy caption")
        self.client.post(self.url("review"), dict(action="Approve", id=p.pk, version=0))
        calendar = self.client.get(self.url("calendar"))
        self.assertContains(calendar, "Copy caption")
        self.assertContains(calendar, "Share to app")
        self.assertContains(calendar, "https://www.tiktok.com/upload")
        self.assertContains(calendar, "https://facebook.com/profile.php?id=12345")
        p.refresh_from_db()
        self.assertEqual(p.status, "Approved")

    def test_setup_guides(self):
        from unittest.mock import patch

        from .setup import guides

        for key, guide in guides.items():
            page = self.client.get(f"/setup/{self.s.pk}/{key}/?check=1")
            self.assertNotContains(page, guide[0])
            self.assertNotContains(page, "developer setup")
        self.u.is_staff = True
        self.u.save()

        with patch.dict(
            "os.environ",
            PUBLIC_URL="https://example.org",
            META_SECRET="never-show-this",
        ):
            for key, guide in guides.items():
                page = self.client.get(f"/setup/{self.s.pk}/{key}/?check=1")
                self.assertContains(page, guide[0])
                self.assertContains(page, f"https://example.org/oauth/{key}/")
                self.assertNotContains(page, "never-show-this")
        self.m.role = "Viewer"
        self.m.save()
        self.assertEqual(
            self.client.get(f"/setup/{self.s.pk}/linkedin/").status_code, 404
        )

    def test_setup_draft(self):
        from unittest.mock import patch

        from django.utils import timezone

        self.test_brand()
        b = d.Brand.objects.get()
        with patch("core.discovery.search", return_value=1):
            for key, mime in [
                ("facebook", "image/jpeg"),
                ("linkedin", None),
                ("x", None),
            ]:
                d.Opportunity.objects.create(
                    brand=b,
                    title="News " + key,
                    query="Design",
                    url="https://example.com",
                    published=timezone.now(),
                    score=50,
                )
                response = self.client.post(
                    f"/setup/{self.s.pk}/{key}/draft/",
                    dict(profile=b.pk, topic="Design"),
                )
                self.assertEqual(response.url, self.url("review"))
                p = d.Post.objects.get(channel=key)
                self.assertEqual(p.status, "Review")
                self.assertIsNone(p.account)
                self.assertIsNone(p.approved_by)
                self.assertEqual(p.media.mime if p.media else None, mime)

    def test_connect_auto_start(self):
        from unittest.mock import patch
        from urllib.parse import parse_qs, urlsplit

        from cryptography.fernet import Fernet
        from django.utils import timezone

        self.test_brand()
        b = d.Brand.objects.get()
        d.Opportunity.objects.create(
            brand=b,
            title="News",
            query="Design",
            url="https://example.org",
            published=timezone.now(),
            score=45,
        )
        with (
            patch.dict(
                "os.environ",
                TOKEN_KEY=Fernet.generate_key().decode(),
                LI_ID="fixture",
                LI_SECRET="fixture",
                LI_VERSION="test",
                PUBLIC_URL="https://testserver",
            ),
            patch(
                "core.networks.exchange",
                return_value={"access_token": "private-fixture"},
            ),
            patch("core.networks.read", return_value={"name": "Sam", "sub": "123"}),
            patch("core.discovery.search", return_value=1),
        ):
            link = self.client.post(
                f"/connect/{self.s.pk}/linkedin/",
                dict(url="linkedin.com/in/sam", profile=b.pk),
            ).url
            state = parse_qs(urlsplit(self.client.post(link).url).query)["state"][0]
            confirm = self.client.get(
                "/oauth/linkedin/?state=" + state + "&code=fixture"
            ).url
            self.assertContains(self.client.get(confirm), "name=start checked")
            response = self.client.post(
                confirm, dict(choice=0, topic="Design", start="on", daily="on")
            )
            self.assertEqual(response.url, self.url("review"))
            self.assertEqual(d.Preferences.objects.get().channel, "linkedin")
            post = d.Post.objects.get()
            self.assertEqual(post.status, "Review")
            self.assertIsNone(post.due)
            self.assertIsNone(post.account)
            self.assertEqual(
                self.client.post(confirm, dict(choice=0, start="on")).status_code, 404
            )


class PortalTests(TestCase):
    def test_public_pages(self):
        from .portal import pages

        for url in ["/", *[f"/{key}/" for key in pages]]:
            self.assertContains(self.client.get(url), "/login/")
        self.assertRedirects(self.client.get("/dashboard/"), "/login/?next=/dashboard/")

    def test_login_lands_in_own_workspace(self):
        user = d.User.objects.create_user("visitor", password="demo-test-pass")
        space = d.Workspace.objects.create(name="Private")
        d.Member.objects.create(user=user, space=space, role="Owner")
        response = self.client.post(
            "/login/",
            {"username": "visitor", "password": "demo-test-pass"},
            follow=True,
        )
        self.assertEqual(response.redirect_chain[-1][0], f"/{space.pk}/overview/")
        self.assertContains(self.client.get("/"), "Open dashboard")


class DirectLogin(TestCase):
    def test_direct(self):
        from unittest.mock import patch
        from urllib.parse import parse_qs, urlsplit

        from cryptography.fernet import Fernet

        user = d.User.objects.create_user("creator")
        space = d.Workspace.objects.create(name="Creator")
        d.Member.objects.create(user=user, space=space, role="Owner")
        self.client.force_login(user)
        path = f"/connect/{space.pk}/instagram/"
        with patch("core.networks.ready", return_value=False):
            page = self.client.get(f"/{space.pk}/social/")
            self.assertContains(page, "Direct account linking is unavailable.")
            self.assertContains(page, "draft →", count=7)
            self.assertNotContains(page, 'disabled aria-describedby="status-')
            self.assertNotContains(page, "name=direct")
            self.assertRedirects(
                self.client.post(path, {"direct": 1}), f"/setup/{space.pk}/instagram/"
            )
            self.assertFalse(d.ConnectionRequest.objects.exists())
        with (
            patch.dict(
                "os.environ",
                TOKEN_KEY=Fernet.generate_key().decode(),
                META_ID="fixture",
                META_SECRET="fixture",
                PUBLIC_URL="https://testserver",
            ),
            patch("core.networks.exchange", return_value={"access_token": "test"}),
            patch(
                "core.networks.identities",
                return_value=[("123", "Creator", "test", "", "myhandle", "bio")],
            ),
        ):
            page = self.client.get(f"/{space.pk}/social/")
            self.assertContains(page, "name=direct value=1>Connect Instagram")
            target = urlsplit(self.client.post(path, {"direct": 1}).url)
            self.assertEqual(target.hostname, "www.facebook.com")
            state = parse_qs(target.query)["state"][0]
            confirm = self.client.get(
                "/oauth/instagram/?state=" + state + "&code=test"
            ).url
            self.assertContains(self.client.get(confirm), "myhandle")
            self.assertFalse(d.Account.objects.exists())
            self.client.post(confirm, {"choice": "0"})
            self.assertTrue(d.Account.objects.get().brand.personal)
            self.assertFalse(d.Post.objects.exists())


class CreativeStudio(TestCase):
    def test_formats(self):
        from io import BytesIO

        from PIL import Image

        from .reels import render

        for style, shape, h in [
            ("tide", "square", 1080),
            ("paper", "portrait", 1350),
            ("aurora", "story", 1920),
        ]:
            data = render("Studio", "Design for one reader.", False, style, shape=shape)
            self.assertEqual(Image.open(BytesIO(data)).size, (1080, h))

    def test_recording(self):
        import tempfile
        import wave
        from io import BytesIO
        from pathlib import Path

        from django.core.files.uploadedfile import SimpleUploadedFile

        from .reels import soundtrack

        buf = BytesIO()
        with wave.open(buf, "wb") as out:
            out.setparams((1, 2, 22050, 0, "NONE", ""))
            out.writeframes(b"\0\0" * 44100)
        with tempfile.TemporaryDirectory() as tmp:
            frames = soundtrack(
                Path(tmp),
                ["My voice"],
                "custom",
                True,
                SimpleUploadedFile("a.wav", buf.getvalue()),
            )
            self.assertEqual(frames, [48])
            self.assertTrue(any((Path(tmp) / "mix.raw").read_bytes()))


class IntegrationSettings(TestCase):
    def test_only_site_admin_can_enable_network(self):
        from unittest.mock import patch

        from cryptography.fernet import Fernet

        from .networks import ready

        user = d.User.objects.create_user("owner", is_staff=True)
        self.client.force_login(user)
        data = dict(provider="META", client="fixture", secret="test-only-secret")
        self.assertEqual(self.client.post("/integrations/", data).status_code, 403)
        user.is_superuser = True
        user.save()
        with patch.dict(
            "os.environ",
            TOKEN_KEY=Fernet.generate_key().decode(),
            PUBLIC_URL="https://testserver",
            META_ID="",
            META_SECRET="",
        ):
            page = self.client.post("/integrations/", data, follow=True)
            self.assertNotContains(page, data["secret"])
            self.assertNotIn(
                data["secret"].encode(), bytes(d.SocialClient.objects.get().credentials)
            )
            self.assertTrue(ready("instagram"))
            self.assertTrue(ready("facebook"))
            self.client.post("/integrations/", dict(provider="META", remove="yes"))
            self.assertFalse(ready("facebook"))


class PrivateTikTokTest(TestCase):
    def test_isolated_login(self):
        from unittest.mock import patch
        from urllib.parse import parse_qs, urlsplit

        from cryptography.fernet import Fernet

        user = d.User.objects.create_user("tester")
        space = d.Workspace.objects.create(name="Test")
        d.Member.objects.create(user=user, space=space, role="Owner")
        self.client.force_login(user)
        with (
            patch.dict(
                "os.environ",
                TOKEN_KEY=Fernet.generate_key().decode(),
                PUBLIC_URL="https://testserver",
            ),
            patch("core.networks.requests.post") as send,
            patch(
                "core.networks.read",
                return_value={
                    "data": {"user": {"open_id": "test-id", "display_name": "Test"}}
                },
            ),
        ):
            data = dict(
                space=space.pk, client="sbtest123456", secret="example-test-secret"
            )
            result = self.client.post("/tiktok-test/", data)
            self.assertNotContains(self.client.get("/tiktok-test/"), data["secret"])
            self.assertFalse(d.SocialClient.objects.exists())
            dest = urlsplit(result.url)
            self.assertEqual(dest.hostname, "www.tiktok.com")
            params = parse_qs(dest.query)
            self.assertEqual(params["client_key"], [data["client"]])
            send.return_value.json.return_value = {
                "access_token": "token",
                "scope": "user.info.basic,video.upload",
            }
            confirm = self.client.get(
                "/oauth/tiktok/?code=example&state=" + params["state"][0]
            )
            self.assertEqual(
                send.call_args.kwargs["data"]["client_secret"], data["secret"]
            )
            self.assertFalse(d.Account.objects.exists())
            self.client.post(confirm.url, {"choice": "0"})
            self.assertTrue(d.Account.objects.get().destination.startswith("sandbox-"))
            page = self.client.get(f"/{space.pk}/social/")
            self.assertContains(page, "TikTok sandbox linked")
            self.assertNotContains(page, "Direct account linking is unavailable")
            other = d.User.objects.create_user("other")
            self.client.force_login(other)
            self.assertEqual(self.client.post("/tiktok-test/", data).status_code, 403)
