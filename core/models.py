from django.contrib.auth.models import User
from django.db import models as m

F = m.ForeignKey
C = m.CASCADE


def label():
    return m.CharField(max_length=120)


class Workspace(m.Model):
    plan = m.CharField(default="Free", max_length=20)
    customer = m.CharField(max_length=120, unique=True, null=True, blank=True)
    billing_time = m.BigIntegerField(default=0)
    agency = F("self", C, null=True, blank=True)
    name = label()
    paused = m.BooleanField(default=True)

    def __str__(self):
        return self.name


class Member(m.Model):
    active_profile = F("Brand", m.SET_NULL, null=True, blank=True)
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
    personal = m.BooleanField(default=False)

    class Meta:
        constraints = [
            m.UniqueConstraint(
                fields=["space"],
                condition=m.Q(personal=True),
                name="one_personal_per_workspace",
            )
        ]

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
    payload = m.BinaryField(blank=True, default=bytes)
    mime = m.CharField(max_length=30, blank=True)

    def __str__(self):
        return f"{self.kind} #{self.pk} · {self.prompt[:60]}"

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


class Campaign(m.Model):
    brand = F(Brand, C)
    name = label()

    def __str__(self):
        return self.name


class Post(m.Model):
    source = F("Opportunity", m.SET_NULL, null=True, blank=True)
    channel = m.CharField(max_length=20, blank=True, default="")
    media = F(Job, m.PROTECT, null=True, blank=True)
    approved_by = F(User, m.SET_NULL, null=True, blank=True)
    approved_version = m.PositiveIntegerField(null=True, blank=True)
    account = F("Account", m.SET_NULL, null=True, blank=True)
    due = m.DateTimeField(null=True, blank=True, db_index=True)
    external = m.CharField(max_length=512, blank=True)
    version = m.PositiveIntegerField(default=0)
    brand = F(Brand, C)
    campaign = F(Campaign, m.SET_NULL, blank=True, null=True)
    text = m.TextField(max_length=3000)
    status = m.CharField(default="Draft", max_length=30)

    def __str__(self):
        return self.text


class Revision(m.Model):
    post = F(Post, C)
    text = m.TextField()
    created = m.DateTimeField(auto_now_add=True)


class Account(m.Model):
    profile_url = m.URLField(max_length=500, blank=True)
    bio = m.TextField(blank=True)
    platform = m.CharField(max_length=32, default="linkedin")
    refresh = m.BinaryField(blank=True, default=bytes)
    destination = m.CharField(max_length=255, blank=True)
    brand = F(Brand, C)
    subject = m.CharField(max_length=255)
    display = label()
    token = m.BinaryField()
    expires = m.DateTimeField()

    class Meta:
        unique_together = ("brand", "platform", "subject")

    def __str__(self):
        return self.display


class Event(m.Model):
    space = F(Workspace, C)
    reference = m.CharField(unique=True, max_length=255)
    created = m.DateTimeField(auto_now_add=True)
    kind = label()


class Opportunity(m.Model):
    selection = m.DateTimeField(null=True, blank=True)
    brand = F(Brand, C)
    query = label()
    title = m.TextField()
    url = m.URLField(max_length=2048)
    publisher = m.TextField()
    published = m.DateTimeField()
    score = m.PositiveIntegerField()
    reason = m.TextField()

    class Meta:
        unique_together = ("brand", "title")


class Preferences(m.Model):
    channel = m.CharField(max_length=20, blank=True, default="")
    prepare = m.BooleanField(default=False)
    brand = m.OneToOneField(Brand, C)
    query = label()
    daily = m.BooleanField(default=False)
    last = m.DateField(null=True)


class ProviderKey(m.Model):
    space = m.OneToOneField(Workspace, C)
    encrypted = m.BinaryField()
    provider = label()


class ConnectionRequest(m.Model):
    manual = m.BooleanField(default=False)
    owner = F(User, C)
    space = F(Workspace, C)
    brand = F(Brand, C, null=True)
    platform = label()
    url = m.URLField(max_length=500)
    nonce = m.CharField(max_length=64, unique=True)
    created = m.DateTimeField(auto_now=True)


class SocialClient(m.Model):
    """Site-wide OAuth app configuration, managed by Orbit superusers only."""

    prefix = m.CharField(max_length=16, primary_key=True)
    credentials = m.BinaryField()


class TikTokSandbox(m.Model):
    owner = F(User, C)
    space = F(Workspace, C)
    credentials = m.BinaryField()

    class Meta:
        unique_together = ("owner", "space")
