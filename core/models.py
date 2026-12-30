from django.db import models as m
from django.contrib.auth.models import User

F = m.ForeignKey
C = m.CASCADE


def name():
    return m.CharField(max_length=120)


class Workspace(m.Model):
    name = name()
    paused = m.BooleanField(default=True)

    def __str__(self):
        return self.name


class Member(m.Model):
    user = F(User, C)
    space = F(Workspace, C)
    role = name()

    class Meta:
        unique_together = ("space", "user")


class Audit(m.Model):
    space = F(Workspace, C)
    actor = F(User, m.SET_NULL, null=True)
    action = name()
    created = m.DateTimeField(auto_now_add=True)
