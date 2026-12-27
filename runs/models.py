"""Durable queue, bounded evidence, and user-owned regression suites."""

import uuid

from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.models import Owned, Snapshot, Workspace


class WorkerPulse(models.Model):
    name = models.CharField(max_length=64, primary_key=True)
    tick = models.DateTimeField(default=timezone.now)
    environments = models.JSONField(default=dict)
    reason = models.CharField(max_length=180, blank=True)


class Run(Owned):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    snapshot = models.ForeignKey(Snapshot, on_delete=models.CASCADE, related_name="runs")
    previous = models.ForeignKey(Snapshot, on_delete=models.CASCADE, related_name="+", null=True)
    source = models.ForeignKey("self", null=True, on_delete=models.SET_NULL, related_name="replays")
    mode = models.CharField(max_length=20)
    build = models.CharField(max_length=12, default="release")
    target = models.CharField(max_length=64)
    config = models.JSONField(default=dict)
    state = models.CharField(max_length=16, default="queued")
    done = models.PositiveIntegerField(default=0)
    total = models.PositiveIntegerField(default=0)
    verdict = models.CharField(max_length=24, blank=True)
    message = models.CharField(max_length=320, blank=True)
    result = models.JSONField(default=dict)
    reserved_ms = models.PositiveIntegerField(default=0)
    storage_bytes = models.PositiveIntegerField(default=0)
    request_digest = models.CharField(max_length=64, blank=True, default="")
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    updated_at = models.DateTimeField(default=timezone.now)
    token = models.UUIDField(null=True, editable=False)

    class Meta:
        indexes = [
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["state", "created_at"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "token"],
                condition=Q(token__isnull=False),
                name="private_run_idempotence",
            ),
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(state__in=["compiling", "running", "cancelling"]),
                name="one_active_run_per_user",
            ),
        ]


class Regression(Owned):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    problem_id = models.CharField(max_length=240)
    digest = models.CharField(max_length=64)
    source = models.ForeignKey(Run, null=True, on_delete=models.SET_NULL, related_name="regressions")
    repaired = models.ForeignKey(Run, null=True, on_delete=models.SET_NULL, related_name="+")
    name = models.CharField(max_length=160)
    input = models.TextField()
    expected = models.TextField()
    notes = models.CharField(max_length=800, blank=True)
    provenance = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "problem_id", "digest"], name="private_regression"),
        ]


class Template(Owned):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    problem_id = models.CharField(max_length=240)
    name = models.CharField(max_length=160)
    workspace = models.ForeignKey(Workspace, on_delete=models.SET_NULL, null=True)
    target = models.CharField(max_length=64)
    cases = models.JSONField(default=list)
    example = models.JSONField(default=dict)
    archive = models.JSONField(default=dict)
    latest = models.ForeignKey(Run, on_delete=models.SET_NULL, null=True, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "problem_id", "name"], name="private_template_suite"
            ),
        ]
