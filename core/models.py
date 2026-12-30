from django.db import models as m
from django.contrib.auth.models import User

F = m.ForeignKey
C = m.CASCADE


def label():
    return m.CharField(max_length=120)


class Workspace(m.Model):
    name = label()
    paused = m.BooleanField(default=True)

    def __str__(self):
        return self.name


class Member(m.Model):
    user = F(User, C)
    space = F(Workspace, C)
    role = label()

    class Meta:
        unique_together = ("space", "user")


class Audit(m.Model):
    space = F(Workspace, C)
    actor = F(User, m.SET_NULL, null=True)
    action = label()
    created = m.DateTimeField(auto_now_add=True)


class Brand(m.Model):
    space = F(Workspace, C)
    name = label()
    website = m.URLField(blank=True)
    industry = label()
    products = m.TextField()
    audience = label()
    markets = label()
    voice = label()
    languages = label()
    objectives = m.TextField()
    competitors = m.TextField(blank=True)
    profiles = m.TextField(blank=True)
    visual_guidelines = m.TextField(blank=True)
    knowledge = m.TextField(blank=True)

    def __str__(self):
        return self.name


class Job(m.Model):
    brand = F(Brand, C)
    kind = label()
    prompt = m.TextField()
    state = m.CharField(max_length=32, default="Queued", db_index=True)
    result = m.TextField(blank=True)
    remote = m.CharField(max_length=255, blank=True)
    asset = m.FileField(upload_to="assets/%Y/%m", blank=True)
    created = m.DateTimeField(auto_now_add=True)
    approved = m.BooleanField(default=False)


class Source(m.Model):
    job = F(Job, C)
    url = m.URLField(max_length=2048)
    title = m.TextField()
