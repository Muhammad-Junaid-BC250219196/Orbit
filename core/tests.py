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
