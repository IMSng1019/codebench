"""Chat history, verified learning records and metering have different lifetimes."""

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class Model(models.Model):
    provider = models.CharField(max_length=60)
    base_url = models.CharField(max_length=300)
    key_ref = models.CharField(max_length=48)  # alias only; operator binds endpoint + key
    protocol = models.CharField(max_length=10, default="chat")
    name = models.CharField(max_length=128)
    context = models.PositiveIntegerField(default=64000)
    output = models.PositiveIntegerField(default=4096)
    timeout = models.PositiveIntegerField(default=90)
    stream = models.BooleanField(default=True)
    stream_usage = models.BooleanField(default=True)
    modern_limit = models.BooleanField(default=False)
    no_store = models.BooleanField(default=True)
    enabled = models.BooleanField(default=False)
    default = models.BooleanField(default=False)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["provider", "name", "protocol"], name="tutor_model"),
            models.UniqueConstraint(fields=["default"], condition=models.Q(default=True), name="tutor_default"),
        ]


class Limits(models.Model):
    daily_requests = models.PositiveIntegerField(default=30)
    monthly_requests = models.PositiveIntegerField(default=300)
    daily_tokens = models.PositiveBigIntegerField(default=0)
    monthly_tokens = models.PositiveBigIntegerField(default=0)
    concurrent = models.PositiveIntegerField(default=1)
    per_minute = models.PositiveIntegerField(default=5)

    class Meta:
        abstract = True


class SiteLimits(Limits):
    """A singleton, locked ahead of the per-account row when admitting requests."""


class Grant(Limits):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    enabled = models.BooleanField(default=False)
    allowed = models.ManyToManyField(Model)


class Usage(models.Model):
    """No message contents. Deleting a chat must not reset a user's spending."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    request_id = models.UUIDField()
    model = models.ForeignKey(Model, on_delete=models.PROTECT)
    provider = models.CharField(max_length=60)
    name = models.CharField(max_length=128)
    purpose = models.CharField(max_length=16, default="teach")
    started = models.DateTimeField(default=timezone.now, db_index=True)
    deadline = models.DateTimeField()
    finished = models.DateTimeField(null=True)
    status = models.CharField(max_length=24, default="running")
    tokens = models.PositiveBigIntegerField()
    estimated = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "request_id"], name="tutor_request")
        ]
        indexes = [
            models.Index(fields=["user", "started"]),
            models.Index(fields=["status", "deadline"]),
        ]


class Thread(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    external_id = models.UUIDField(default=uuid.uuid4)
    scope = models.CharField(max_length=16)
    subject = models.CharField(max_length=240)
    title = models.CharField(max_length=100)
    draft = models.TextField(blank=True)
    revision = models.PositiveIntegerField(default=1)
    summary = models.TextField(blank=True)
    summary_sources = models.JSONField(default=list)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "external_id"], name="tutor_chat_key")
        ]
        indexes = [models.Index(fields=["user", "scope", "subject", "updated"])]


class Turn(models.Model):
    thread = models.ForeignKey(Thread, on_delete=models.CASCADE, related_name="turns")
    # Imported conversations never affect metering or independently grant evidence.
    usage = models.OneToOneField(Usage, null=True, on_delete=models.SET_NULL)
    snapshot = models.ForeignKey("core.Snapshot", null=True, on_delete=models.SET_NULL)
    question = models.TextField()
    answer = models.TextField(blank=True)
    mode = models.CharField(max_length=12)
    hint = models.PositiveSmallIntegerField(default=1)
    level = models.PositiveSmallIntegerField(default=0)
    labels = models.JSONField(default=list)
    sources = models.JSONField(default=list)
    files = models.JSONField(default=list)
    candidates = models.JSONField(default=list)
    reusable = models.BooleanField(default=True)
    review_saved = models.BooleanField(default=False)
    created = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["thread", "id"])]


class Edit(models.Model):
    turn = models.ForeignKey(Turn, on_delete=models.CASCADE)
    result = models.ForeignKey("core.Snapshot", on_delete=models.CASCADE)
    undone = models.BooleanField(default=False)


class MemorySettings(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    enabled = models.BooleanField(default=True)


class Memory(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    external_id = models.UUIDField(default=uuid.uuid4)
    # Derived memories go away when their source goes away. Independent evidence lives in core.
    origin = models.ForeignKey(Thread, null=True, on_delete=models.CASCADE)
    kind = models.CharField(max_length=16)
    text = models.CharField(max_length=180)
    skill = models.CharField(max_length=80, blank=True)
    evidence = models.JSONField(default=list)
    state = models.CharField(max_length=12, default="active")
    pinned = models.BooleanField(default=False)
    expires = models.DateTimeField(null=True)
    verified = models.DateTimeField(default=timezone.now)
    recent_successes = models.JSONField(default=list)
    created = models.DateTimeField(default=timezone.now)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "external_id"], name="tutor_memory_key")
        ]
        indexes = [models.Index(fields=["user", "state", "skill"])]
