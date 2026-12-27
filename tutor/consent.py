"""Construct and sign exactly what the learner approved. No stored attachment payloads."""

import hashlib
import uuid
from dataclasses import dataclass

from django.core import signing

from core.http import Error, check_int, choice
from core.models import Attempt, Plan, Profile, Snapshot
from core.roadmap import GOALS
from curriculum import EXTERNAL, LESSONS, PROBLEMS

from . import memory, meter, network, teaching
from .checks import canonical, flag, ids, items, no_secret, text, uid
from .models import Model, Thread

KINDS = ("statement", "run", "notes", "course", "selection", "skills", "manifest")
LANGUAGES = {"cpp17": "GNU++17", "cpp20": "GNU++20", "python3": "Python 3"}
TICKET_SALT = "tutor.approve.v1"
EXTERNALS = {row["id"] for row in EXTERNAL}


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def public_model(model):
    return {
        "id": model.pk,
        "name": model.name,
        "provider": model.provider,
        "protocol": model.protocol,
        "default": model.default,
        "stream": model.stream,
        "output": model.output,
        "context": model.context,
        "ready": network.configured(model),
    }


def course(scope, subject):
    key = subject if scope == "lesson" else PROBLEMS.get(subject, {}).get("lesson")
    lesson = LESSONS.get(key)
    if not lesson:
        return None
    return {
        "id": key,
        "title": lesson["title"],
        "version": lesson["version"],
        "text": "\n".join([lesson["scope"], *lesson["steps"][:2]])[:1600],
    }


def published_candidates(user, scope, subject):
    from core.policy import candidates

    seen = {subject}
    result = []
    for entry in candidates(user, scope, subject):
        key = entry["id"]
        # Public material only. Never offer a private title or another user's notebook.
        if key in seen or (key not in PROBLEMS and key not in EXTERNALS):
            continue
        seen.add(key)
        other = PROBLEMS.get(key, {})
        result.append(
            {
                **entry,
                "difference": other.get("scope") or entry["reason"],
                "external": key in EXTERNALS,
            }
        )
        if len(result) >= 10:
            break
    # Optional extension only. Never infer an external AC from a local run.
    seen.update(
        Attempt.objects.filter(user=user, status="independent").values_list("problem_id", flat=True)
    )
    seen.update(
        Plan.objects.filter(user=user, kind="problem", done=False).values_list("ref", flat=True)
    )
    seen.update(
        Attempt.objects.filter(
            user=user, external="AC", self_rating="independent", help_level__lt=2
        ).values_list("problem_id", flat=True)
    )
    skills = set(memory.related_skills(user, scope, subject))
    extensions = [r for r in EXTERNAL if r["id"] not in seen and skills.intersection(r["skills"])]
    if subject == "cooling":
        extensions.sort(key=lambda r: r["id"] != "313/B")
        result.sort(key=lambda r: r["id"] != "segments")
    for i, item in enumerate(extensions[:2]):
        at = 1 if not i and subject == "cooling" and result else len(result)
        result.insert(
            at,
            {
                **item,
                "source": "Codeforces" if item["platform"] == "cf" else "洛谷",
                "difference": "换到原站题意与输入格式，先独立手算一个边界。",
                "external": True,
            },
        )
    return result


def snapshot_for(user, scope, subject, snapshot_id):
    if snapshot_id is None:
        return None
    if scope not in ("problem", "review"):
        raise Error("当前场景不能附带代码快照。")
    return Snapshot.objects.select_related("workspace").get(
        pk=check_int(snapshot_id),
        user=user,
        workspace__user=user,
        workspace__problem_id=subject,
    )


def source_files(snapshot):
    if not snapshot:
        return {}
    return {
        path: content
        for path, content in snapshot.files.items()
        if path.lower().endswith((".cpp", ".cc", ".cxx", ".c", ".h", ".hpp", ".hxx", ".py"))
    }


def token_bound(messages):
    """Portable conservative planning estimate, not a model tokenizer or a cost guarantee."""
    return len(canonical(messages).encode()) + 16 * len(messages) + 32


def learning_summary(user, scope, subject):
    """Only public labels and the learner's chosen study settings, never their raw notes."""
    from core.policy import skill_summary

    settings, _ = Profile.objects.get_or_create(user=user)
    lines = []
    if settings:
        if settings.goal in GOALS:
            lines.append(f"我的目标　{GOALS[settings.goal]}")
        if settings.focus in LESSONS:
            lines.append(f"当前专题　{LESSONS[settings.focus]['title']}")
        lines.append(f"本次可用时间　{settings.minutes} 分钟")
    evidence = skill_summary(user, scope, subject)
    if evidence:
        lines.append(evidence)
    return "\n".join(lines)


@dataclass
class Approved:
    user: object
    thread: Thread
    model: Model
    snapshot: Snapshot | None
    question: str
    mode: str
    hint: int
    files: list
    sources: list
    labels: list
    candidates: list
    messages: list
    history_count: int
    skipped: int
    budget: int
    items: list

    def fingerprint(self):
        return digest(
            [
                self.user.pk,
                self.thread.pk,
                self.model.pk,
                self.model.updated.isoformat(),
                self.snapshot.pk if self.snapshot else None,
                self.sources,
                self.messages,
                self.candidates,
                self.mode,
                self.hint,
                self.labels,
                self.budget,
            ]
        )

    def preview(self):
        ticket = signing.dumps([self.fingerprint(), str(uuid.uuid4())], salt=TICKET_SALT)
        return {
            "ticket": ticket,
            "model": public_model(self.model),
            "mode": self.mode,
            "question": self.question,
            "materials": self.items,
            "history": self.messages[1:-1],
            "skipped": self.skipped,
            "budget": self.budget,
            "instructions": self.messages[0]["content"],
        }

    def verify(self, ticket):
        try:
            value, request_id = signing.loads(text(ticket, 512), salt=TICKET_SALT, max_age=600)
        except signing.BadSignature:
            raise Error("预览已过期，请重新核对发送内容。", 409, "stale") from None
        if value != self.fingerprint():
            raise Error("模型、快照或授权材料已变化，请重新预览。", 409, "stale")
        return uuid.UUID(request_id)


def build(user, data):
    """Rebuilt within the admission transaction so stale approvals cannot be re-used."""
    from core.policy import guard_ai, study_allowed

    # Treat a contest or independent assessment as an account-wide barrier before
    # validating any identifiers (including malformed or missing thread IDs).
    study_allowed(user)
    thread = Thread.objects.get(user=user, pk=check_int(data.get("thread")))
    scope, subject = thread.scope, thread.subject
    guard_ai(user, scope, subject)
    model = Model.objects.get(pk=check_int(data.get("model")))
    meter.require_grant(user, model)
    if not network.configured(model):
        raise Error("模型尚未绑定有效密钥或服务地址，请联系管理员。", 409, "unconfigured")
    mode = choice(data.get("mode"), teaching.MODES, "讲解方式")
    hint = check_int(data.get("hint", 1), 1, 3, "提示级别")
    question = (
        text(data.get("question", ""), 6000, empty=True, name="问题").strip() or teaching.MODES[mode]
    )
    snapshot = snapshot_for(user, scope, subject, data.get("snapshotId"))
    materials, labels, sources, followups = [], [], [], []

    def attach(kind, label, body, *, tag=None):
        materials.append({"kind": kind, "label": label, "text": no_secret(body)})
        labels.append({"kind": kind, "label": label})
        sources.append(tag or f"{kind}:{digest([kind, label, body])}")

    if snapshot and flag(data, "language", True):
        attach("language", "编程语言", LANGUAGES.get(snapshot.language, snapshot.language))
    available = source_files(snapshot)
    files = []
    for path in items(data.get("files", []), 20):
        path = text(path, 240)
        if path not in available or path in files:
            raise Error("只能附带本次快照中明确勾选的源码。", 400, "file")
        files.append(path)
        attach("file", path, available[path])
    for material in items(data.get("materials", []), 24):
        if not isinstance(material, dict):
            raise Error("材料格式错误。")
        kind = choice(material.get("kind"), KINDS, "材料类型")
        label = text(material.get("label"), 120)
        body = text(material.get("text"), 180000, name="材料")
        attach(kind, label, body)
        if material.get("sourceTurn") is not None:
            if kind != "selection":
                raise Error("追问必须来自当前会话。")
            followup = thread.turns.filter(pk=check_int(material["sourceTurn"]), reusable=True).first()
            if not followup:
                raise Error("追问来源已失效，请移除该引用。", 409, "stale")
            labels[-1]["sourceTurn"] = followup.pk
            # A quotation inherits the original dependencies, not a permanent new
            # attachment grant of its own. Check them after the complete selection.
            sources.pop()
            followups.append(followup)
        if kind == "run" and material.get("runId") is not None:
            from runs.models import Run

            run = Run.objects.select_related("snapshot").get(
                user=user,
                snapshot__user=user,
                snapshot__workspace__user=user,
                snapshot__workspace__problem_id=subject,
                pk=uid(material["runId"]),
            )
            # Keep local provenance, without sending internal run IDs or other cases to the model.
            labels[-1].update(runId=str(run.pk), version=run.snapshot.version)
            sources.append(f"run:{run.pk}")
    if flag(data, "useLesson", True) and mode not in ("term", "meaning", "hint", "quiz"):
        summary = course(scope, subject)
        if summary:
            attach("lesson", summary["title"], summary["text"])
    if flag(data, "useSkills"):
        skills = learning_summary(user, scope, subject)
        if skills:
            attach("skills", "本人的技能摘要", skills)
    selected_memories = ids(data.get("memoryIds", []), 5)
    if flag(data, "suspendMemory"):
        if selected_memories:
            raise Error("本轮已停用记忆，请先移除所选记忆。", 409, "stale")
        labels.append({"kind": "memoryOff", "label": "本轮未使用长期记忆"})
    if selected_memories:
        current = {row.pk: row for row in memory.relevant(user, scope, subject)}
        for pk in selected_memories:
            if pk not in current:
                raise Error("某条记忆已失效，请刷新材料。", 409, "stale")
            row = current[pk]
            attach("memory", f"{memory.KINDS[row.kind]} #{row.pk}", row.text, tag=memory.source(row))
            labels[-1]["memoryId"] = row.pk
    candidate_ids = []
    if mode not in teaching.SHIELDED and flag(data, "useCandidates", True):
        offered = published_candidates(user, scope, subject)
        if offered:
            candidate_ids = [r["id"] for r in offered]
            shortlist = [
                {k: row.get(k) for k in ("id", "title", "skills", "minutes")} for row in offered
            ]
            attach("candidates", "候选清单", canonical(shortlist))
    active = set(sources)
    history = flag(data, "useHistory", True)
    if (
        history
        and flag(data, "useSummary", True)
        and thread.summary
        and set(thread.summary_sources).issubset(active)
    ):
        attach("summary", "我确认的会话摘要", thread.summary)
    available_sources = set(sources)

    def permitted(turn):
        if mode in teaching.SHIELDED and turn.mode != mode:
            return False
        if mode == "hint" and turn.hint > hint:
            return False
        return set(turn.sources).issubset(available_sources)

    if any(not permitted(row) for row in followups):
        raise Error("这段追问仍引用已移除的材料。请去掉追问引用，或重新勾选原材料。", 409, "stale")
    # Keep the question separate from the untrusted material collection.
    system = {"role": "system", "content": teaching.prompt(mode, hint)}
    request = {"role": "user", "content": canonical({"本轮问题": question, "所选材料": materials})}
    used = token_bound([system, request]) + model.output
    if used > model.context:
        raise Error(
            f"所选内容按保守估算需 {used} token，超过上下文上限 {model.context}。请精简或只选相关片段。",
            413,
            "context",
        )

    pairs, count = [], 0
    if history:
        # No chain of summaries can re-introduce a removed file, note or memory:
        # every eligible previous dependency must be covered by *this* explicit selection.
        recent = thread.turns.filter(reusable=True).exclude(answer="").order_by("-pk")
        count = recent.count()
        for row in recent[:12]:
            if not permitted(row):
                continue
            pair = [
                {"role": "user", "content": row.question},
                {"role": "assistant", "content": row.answer},
            ]
            if used + token_bound(pair) > model.context:
                break
            used += token_bound(pair)
            pairs.insert(0, pair)
    if pairs:
        labels.append({"kind": "history", "label": f"同题历史 · {len(pairs)} 轮"})
    messages = [system, *(item for pair in pairs for item in pair), request]
    no_secret(canonical(messages))
    return Approved(
        user=user,
        thread=thread,
        model=model,
        snapshot=snapshot,
        question=question,
        mode=mode,
        hint=hint,
        files=files,
        sources=sources,
        labels=labels,
        candidates=candidate_ids,
        messages=messages,
        history_count=len(pairs),
        skipped=count - len(pairs),
        budget=used,
        items=materials,
    )
