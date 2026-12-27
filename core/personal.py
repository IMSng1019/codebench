from django.db import transaction

from curriculum import LESSONS
from runner.protocol import LANGUAGES
from runs.services import languages

from .auth import _profile
from .http import Error, api, check_int, check_string, choice
from .models import Notebook, Profile, Snapshot
from .policy import active_contest, problem_exists, study_allowed
from .roadmap import GOALS

NUMERIC_PREFS = {
    "split": (24, 76),
    "panel": (14, 72),
    "teacher": (22, 85),
    "font": (11, 28),
    "indent": (2, 8),
}
TOGGLE_PREFS = {"swapped", "reduceMotion", "levelNotices", "wrap", "lineNumbers", "showTree"}
CATEGORIES = ("note", "review", "template", "bookmark", "scratch", "snippet")


@api("POST")
@transaction.atomic
def preferences(request):
    row, _ = Profile.objects.get_or_create(user=request.user)
    data = request.data
    fields = set()
    if "minutes" in data:
        row.minutes = check_int(data["minutes"], 1, 720)
        fields.add("minutes")
    if "goal" in data:
        row.goal = choice(data["goal"], GOALS)
        fields.add("goal")
    if "focus" in data:
        row.focus = choice(data["focus"], ["", *LESSONS])
        fields.add("focus")
    if "language" in data:
        row.language = choice(data["language"], languages(), "可用语言")
        fields.add("language")
    if "intervals" in data:
        values = data["intervals"]
        if not isinstance(values, list) or not 2 <= len(values) <= 12:
            raise Error("请设置 2–12 个递增的复习天数。")
        days = [check_int(day, 1, 720, "复习间隔") for day in values]
        if sorted(set(days)) != days:
            raise Error("复习间隔需要从小到大且不能重复。")
        row.intervals = days
        fields.add("intervals")
    prefs = data.get("prefs", {})
    if not isinstance(prefs, dict):
        raise Error("设置无效。")
    for key, value in prefs.items():
        if key == "theme":
            row.prefs[key] = choice(value, ("system", "dark", "light"))
        elif key in NUMERIC_PREFS:
            row.prefs[key] = check_int(value, *NUMERIC_PREFS[key])
        elif key in TOGGLE_PREFS and type(value) is bool:
            row.prefs[key] = value
        elif key == "lastTabs":
            if not isinstance(value, list) or len(value) > 12:
                raise Error("标签页过多。")
            row.prefs[key] = [check_int(k) for k in value]
        else:
            raise Error("未知设置。")
        fields.add("prefs")
    if fields:
        row.save(update_fields=fields)
    return _profile(request.user)


def note_dict(n):
    return {
        "id": n.pk,
        "category": n.category,
        "title": n.title,
        "body": n.body,
        "lesson": n.lesson,
        "ref": n.problem_id,
        "snapshot": n.snapshot_id,
        "template": n.template_id,
        "language": n.language,
        "updated": n.updated_at,
        "version": n.version,
    }


def note_data(user, data):
    category = choice(data.get("category"), CATEGORIES)
    ref = check_string(data.get("ref", ""), 240, empty=True)
    if ref and not problem_exists(user, ref):
        raise Error("此题不可访问。", 404)
    lesson = choice(data.get("lesson", ""), ["", *LESSONS])
    snap = data.get("snapshot")
    if snap is not None:
        snap = Snapshot.objects.select_related("workspace").get(
            user=user, workspace__user=user, pk=check_int(snap)
        )
        if ref and snap.workspace.problem_id != ref:
            raise Error("题目与代码版本不对应。")
    template = data.get("template")
    if template is not None:
        template = Notebook.objects.get(
            user=user, category__in=["template", "snippet"], pk=check_int(template)
        )
    return {
        "category": category,
        "problem_id": ref,
        "lesson": lesson,
        "snapshot": snap,
        "template": template,
        "title": check_string(data.get("title"), 180),
        "body": check_string(data.get("body", ""), 200000, empty=True),
        "language": choice(data.get("language", ""), ["", *LANGUAGES]),
    }


@api("GET", "POST")
@transaction.atomic
def notebook(request):
    user = request.user
    items = Notebook.objects.filter(user=user).order_by("-updated_at")
    contest = active_contest(user)
    if request.method == "GET" and contest and contest.rules.get("templates"):
        items = items.filter(category__in=["template", "snippet"])
    else:
        study_allowed(user)
    if request.method == "GET":
        for field, param in [("problem_id", "ref"), ("lesson", "lesson"), ("category", "category")]:
            if param in request.GET:
                items = items.filter(**{field: request.GET[param]})
        return {"items": [note_dict(n) for n in items]}
    data = request.data
    if "id" in data:
        row = items.get(pk=check_int(data["id"]))
        if row.version != check_int(data.get("version")):
            raise Error("别处已编辑，请刷新后比较。", 409, "conflict")
        if data.get("delete") is True:
            row.delete()
            return {"ok": True}
        for k, v in note_data(user, data).items():
            setattr(row, k, v)
        if row.template_id == row.pk:
            raise Error("模板不能链接自身。")
        row.version += 1
        row.save()
    else:
        fields = note_data(user, data)
        if fields["category"] == "bookmark":
            existing = items.filter(
                category="bookmark", lesson=fields["lesson"], problem_id=fields["problem_id"]
            ).first()
            if existing:
                return note_dict(existing)
        row = Notebook.objects.create(user=user, **fields)
    return note_dict(row)
