"""All private entities have an explicit owner, including immutable snapshots."""

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

USER = settings.AUTH_USER_MODEL


class Owned(models.Model):
    user = models.ForeignKey(USER, on_delete=models.CASCADE)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        abstract = True


class Audit(models.Model):
    user = models.ForeignKey(USER, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=72)
    detail = models.CharField(max_length=256, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Credential(models.Model):
    """One-use invites have no subject. Reset tickets always have one."""

    issued_by = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="issued_credentials")
    subject = models.ForeignKey(USER, null=True, on_delete=models.CASCADE)
    digest = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True)
    revoked = models.BooleanField(default=False)


class LoginBucket(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    attempts = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)


class Device(Owned):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session_key = models.CharField(max_length=40, unique=True)
    label = models.CharField(max_length=80)
    last_active = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()


class Profile(models.Model):
    user = models.OneToOneField(USER, primary_key=True, on_delete=models.CASCADE)
    minutes = models.PositiveSmallIntegerField(default=45)
    goal = models.CharField(max_length=64, default="green")
    focus = models.CharField(max_length=64, blank=True)
    language = models.CharField(max_length=16, default="cpp17")
    prefs = models.JSONField(default=dict)
    intervals = models.JSONField(default=list)
    last_ref = models.CharField(max_length=240, blank=True)
    last_kind = models.CharField(max_length=16, blank=True)


class PersonalProblem(Owned):
    problem_id = models.CharField(max_length=240)
    platform = models.CharField(max_length=24)
    title = models.CharField(max_length=180)
    url = models.CharField(max_length=500, blank=True)
    skills = models.JSONField(default=list)
    revision = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "problem_id"], name="personal_problem")]


class Statement(Owned):
    problem = models.ForeignKey(PersonalProblem, on_delete=models.CASCADE, related_name="statements")
    version = models.PositiveIntegerField()
    original = models.TextField()
    content = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["problem", "version"], name="statement_version")]


class Illustration(Owned):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    data = models.BinaryField()
    digest = models.CharField(max_length=64)


class Contest(Owned):
    name = models.CharField(max_length=120)
    mode = models.CharField(max_length=16)
    problems = models.JSONField()
    rules = models.JSONField()
    board = models.JSONField(default=dict)
    focus = models.CharField(max_length=240, blank=True)
    ends_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True)
    review = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user"], condition=Q(finished_at__isnull=True), name="active_contest"
            )
        ]


class ContestEvent(Owned):
    contest = models.ForeignKey(Contest, on_delete=models.CASCADE, related_name="events")
    problem_id = models.CharField(max_length=240)
    kind = models.CharField(max_length=24)
    minute = models.PositiveIntegerField()
    detail = models.CharField(max_length=600, blank=True)


class Attempt(Owned):
    """An independent part is sealed before a subsequent assisted part is opened."""

    problem_id = models.CharField(max_length=240)
    content_version = models.PositiveIntegerField(default=1)
    mode = models.CharField(max_length=16, default="practice")
    finished_at = models.DateTimeField(null=True)
    status = models.CharField(max_length=16, default="open")
    help_level = models.PositiveSmallIntegerField(default=0)
    help_log = models.JSONField(default=list)
    verified_at = models.DateTimeField(null=True)
    verified_by = models.CharField(max_length=100, blank=True)
    answer = models.IntegerField(null=True)
    failed_groups = models.JSONField(default=list)
    skill_ids = models.JSONField(default=list)
    dimensions = models.JSONField(default=list)
    cause = models.CharField(max_length=48, blank=True)
    method = models.CharField(max_length=600, blank=True)
    reflection = models.TextField(blank=True)
    elapsed = models.PositiveIntegerField(default=0)
    breaks = models.PositiveIntegerField(default=0)
    self_rating = models.CharField(max_length=24, blank=True)
    external = models.CharField(max_length=24, blank=True)
    revisited = models.BooleanField(default=False)
    source = models.CharField(max_length=128, blank=True)

    class Meta:
        indexes = [models.Index(fields=["user", "problem_id", "-created_at"])]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "problem_id"],
                condition=Q(finished_at__isnull=True),
                name="active_attempt",
            ),
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(finished_at__isnull=True, mode="independent"),
                name="active_exam",
            ),
        ]


class Workspace(Owned):
    problem_id = models.CharField(max_length=240)
    contest = models.ForeignKey(Contest, null=True, blank=True, on_delete=models.CASCADE)
    slot = models.CharField(max_length=64, default="main")
    language = models.CharField(max_length=16, default="cpp17")
    head = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)
    view = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "problem_id", "slot", "language"],
                condition=Q(contest__isnull=True),
                name="regular_workspace",
            ),
            models.UniqueConstraint(
                fields=["user", "problem_id", "contest", "slot", "language"],
                condition=Q(contest__isnull=False),
                name="contest_workspace",
            ),
        ]
        indexes = [models.Index(fields=["user", "-updated_at"])]


class Snapshot(Owned):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="snapshots")
    attempt = models.ForeignKey(Attempt, null=True, on_delete=models.SET_NULL)
    version = models.PositiveIntegerField()
    language = models.CharField(max_length=16, default="cpp17")
    files = models.JSONField(default=dict)
    targets = models.JSONField(default=list)
    cases = models.JSONField(default=list)
    folders = models.JSONField(default=list)
    reason = models.CharField(max_length=48, default="save")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["workspace", "version"], name="snapshot_version")
        ]


class Evidence(Owned):
    """Facts deduplicated at their source. Never trust a browser-supplied verdict."""

    key = models.CharField(max_length=190)
    kind = models.CharField(max_length=32)
    ref = models.CharField(max_length=240)
    version = models.PositiveIntegerField(default=1)
    attempt = models.ForeignKey(Attempt, null=True, on_delete=models.CASCADE)
    snapshot = models.ForeignKey(Snapshot, null=True, on_delete=models.SET_NULL)
    detail = models.JSONField(default=dict)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "key"], name="fact_once")]


class RewardRules(models.Model):
    """Append-only site-wide tariff. Past events keep their original amount."""

    version = models.PositiveIntegerField(primary_key=True)
    amounts = models.JSONField()
    created_at = models.DateTimeField(default=timezone.now)
    author = models.ForeignKey(USER, on_delete=models.PROTECT)


class Reward(Owned):
    event = models.CharField(max_length=320)
    rule = models.CharField(max_length=36)
    rule_version = models.PositiveIntegerField(default=1)
    ref = models.CharField(max_length=240)
    amount = models.PositiveSmallIntegerField()
    attempt = models.ForeignKey(Attempt, null=True, on_delete=models.CASCADE)
    valid = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "event"], name="award_once")]


class Plan(Owned):
    ref = models.CharField(max_length=240)
    kind = models.CharField(max_length=16, default="problem")
    intent = models.CharField(max_length=16, blank=True)
    pinned = models.BooleanField(default=False)
    postponed_until = models.DateField(null=True)
    done = models.BooleanField(default=False)
    reason = models.CharField(max_length=320, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "kind", "ref"], name="task_once")]


class Notebook(Owned):
    """Notes, snippets, bookmarks and personal skill summaries with optional backlinks."""

    category = models.CharField(max_length=16)
    title = models.CharField(max_length=180)
    body = models.TextField(blank=True)
    problem_id = models.CharField(max_length=240, blank=True)
    lesson = models.CharField(max_length=80, blank=True)
    snapshot = models.ForeignKey(Snapshot, null=True, on_delete=models.SET_NULL)
    template = models.ForeignKey("self", null=True, on_delete=models.SET_NULL)
    language = models.CharField(max_length=16, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    version = models.PositiveIntegerField(default=1)
