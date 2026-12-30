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
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_brand(self):
        self.client.post(
            self.url("brands"),
            dict(
                action="save",
                **{
                    k: "test"
                    for k in "name industry products audience markets voice languages objectives".split()
                },
            ),
        )
        self.assertEqual(self.s.brand_set.count(), 1)

    def test_sources(self):
        from .providers import run
        from unittest.mock import patch

        self.test_brand()
        j = self.s.brand_set.first().job_set.create(kind="research")
        with patch("core.providers.call") as call:
            part = dict(type="output_text", text="topic", annotations=[])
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
        from .media import generate
        from unittest.mock import Mock, patch

        with patch("core.media.save") as save:
            api = Mock()
            api.return_value.json.return_value = {"data": [{"b64_json": "YQ=="}]}
            j = Mock(prompt="art")
            j.brand.visual_guidelines = "minimal"
            generate(j, api)
            save.assert_called_once_with(j, b"a", "png")

    def test_video(self):
        from .media import video
        from unittest.mock import Mock, patch

        self.test_brand()
        with patch.dict("os.environ", OPENAI_API_KEY="fixture"):
            self.client.post(self.url("videos"), dict(action="generate", prompt="test"))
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
                    for k in "name industry products audience markets voice languages objectives".split()
                },
            ),
        )
        self.assertEqual(d.Brand.objects.count(), 1)

    def test_pages(self):
        from .views import nav

        self.test_brand()
        for page in nav:
            self.assertEqual(self.client.get(self.url(page)).status_code, 200)
