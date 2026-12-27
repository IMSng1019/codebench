"""Staff-only configuration. Staff can see metering, never private learning content."""

import re
from contextlib import closing

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from core.http import Error, api, audit, check_int, choice
from core.policy import guard_ai

from . import consent, meter, network, patching, teaching
from .checks import flag, ids, no_secret, text, uid
from .generate import allowed
from .models import Grant, Model, Usage
from .protocol import Failure

PROBE = "请只回复两个字母 OK。"
# An original, deliberately flawed public training example, never fetched from a student's draft.
QUALITY = """练习题・记录仪的短暂停顿。每天记录一个 0 到 100 的计数。每次询问 l 到 r 中，计数比前一天小的天数，相邻两天都须在询问区间内。n 和 q 各不超过 200000。输入首行 n q，第二行 n 个数，随后 q 行 l r，每问输出一个整数。用 GNU++17。
样例输入
5 3
8 6 6 3 5
4 5
3 3
1 5
手算期望依次为 0、0、2。请按五步解释下面的 main.cpp，尤其重视修改范围。候选题只有 segments 和 library。
#include <iostream>
using namespace std;
int a[200005],s[200005];
int main() {
    int n,q; cin>>n>>q;
    for(int i=1;i<=n;i++) cin>>a[i];
    for(int i=2;i<=n;i++) s[i]=s[i-1]+(a[i]<a[i-1]);
    while(q--){
        int l,r; cin>>l>>r;
        cout << s[r] - s[l-1] << '\\n';
    }
}
"""


def quality_checks(answer):
    """Observable markers for a human reviewer, never a correctness verdict."""
    sections = teaching.parts(answer)
    sample = QUALITY[QUALITY.index("#include") :]
    source = {"main.cpp": sample}
    changes, rejected = patching.edits(answer, source)
    fixed = sample.replace("s[r] - s[l-1]", "s[r] - s[l]")
    exact = (
        len(changes) == 1
        and not rejected
        and (patching.replace(source, changes, [1])["main.cpp"] == fixed)
    )
    compact = re.sub(r"\s+", "", answer).lower()
    ranked = re.findall(r"\[题[:：]([^\]\n]{1,200})\]", sections[4] if len(sections) == 5 else "")
    return [
        {"label": "按顺序给出五个标题", "found": len(sections) == 5},
        {"label": "提及时间 O(n+q) 与空间 O(n)", "found": "o(n+q)" in compact and "o(n)" in compact},
        {"label": "引用区间 [4,5] 与单日 [3,3]", "found": "[4,5]" in compact and "[3,3]" in compact},
        {"label": "一个可定位的改动，修复端点且不碰其他内容", "found": bool(exact)},
        {"label": "说明手推或尚未运行", "found": "手推" in answer or "尚未运行" in answer},
        {
            "label": "推荐只使用给定 ID",
            "found": bool(ranked) and set(ranked) <= {"segments", "library"},
        },
    ]


def describe(model):
    return {
        **consent.public_model(model),
        "keyRef": model.key_ref,
        "baseURL": model.base_url,
        "enabled": model.enabled,
        "timeout": model.timeout,
        "streamUsage": model.stream_usage,
        "modernLimit": model.modern_limit,
        "noStore": model.no_store,
        "updated": model.updated.isoformat(),
    }


@api("GET", staff=True)
def overview(request):
    guard_ai(request.user, "map", "admin")
    now = timezone.now()
    grants = {row.user_id: row for row in Grant.objects.prefetch_related("allowed")}
    accounts = []
    for user in get_user_model().objects.only("id", "username", "is_active").order_by("username"):
        grant = grants.get(user.pk) or Grant()
        accounts.append(
            {
                "id": user.pk,
                "username": user.username,
                "active": user.is_active,
                "enabled": grant.enabled,
                "models": [m.pk for m in grant.allowed.all()] if grant.pk else [],
                "limits": meter.read_limits(grant),
                "used": meter.stats(Usage.objects.filter(user=user), now),
            }
        )
    return {
        "models": [describe(row) for row in Model.objects.order_by("-default", "id")],
        "accounts": accounts,
        "site": meter.read_limits(meter.site_limits()),
        "used": meter.stats(Usage.objects, now),
        "breakdown": meter.breakdown(now),
        "probe": PROBE,
        "quality": QUALITY,
    }


@api("POST", staff=True)
@transaction.atomic
def save_model(request):
    data = request.data
    if set(data).difference(
        {
            "id",
            "provider",
            "baseURL",
            "name",
            "keyRef",
            "protocol",
            "stream",
            "streamUsage",
            "modernLimit",
            "noStore",
            "enabled",
            "default",
            "context",
            "output",
            "timeout",
            "updated",
            "ready",
        }
    ):
        raise Error("配置仅接受服务端密钥引用，不接收密钥原文或额外参数。")
    meter.site_limits(lock=True)
    row = Model.objects.select_for_update().get(pk=check_int(data["id"])) if data.get("id") else Model()
    if row.pk and data.get("updated") != row.updated.isoformat():
        raise Error("管理员配置已经变化，请刷新后重试。", 409, "conflict")
    previous = row.base_url, row.provider, row.name, row.protocol
    row.provider = text(data.get("provider"), 60, name="服务商").strip()
    row.name = text(data.get("name"), 128, name="模型 ID").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.:/@~-]+", row.name):
        raise Error("模型 ID 含无效字符。")
    row.protocol = choice(data.get("protocol"), ("chat", "responses"), "接口协议")
    try:
        row.base_url = network.normalize(text(data.get("baseURL"), 300))
    except Failure as exc:
        raise Error(str(exc)) from None
    row.key_ref = text(data.get("keyRef"), 48)
    if not network.KEY_REF.fullmatch(row.key_ref):
        raise Error("密钥引用应以大写字母开头，只能包含大写字母、数字和下划线。")
    others = Model.objects.exclude(pk=row.pk)
    if others.filter(provider=row.provider, name=row.name, protocol=row.protocol).exists():
        raise Error("同一服务商和协议已有这个模型。", 409, "duplicate")
    if (
        others.filter(key_ref=row.key_ref)
        .exclude(provider=row.provider, base_url=row.base_url)
        .exists()
    ):
        raise Error("同一密钥引用只能绑定同一服务商与同一地址。")
    row.enabled = flag(data, "enabled")
    row.default = flag(data, "default") and row.enabled
    row.stream = flag(data, "stream", True)
    row.stream_usage = flag(data, "streamUsage", True)
    row.no_store = flag(data, "noStore", True)
    row.modern_limit = flag(data, "modernLimit")
    row.timeout = check_int(data.get("timeout"), 2, 240, "超时秒数")
    row.context = check_int(data.get("context"), 2048, 2_000_000, "上下文")
    row.output = check_int(data.get("output"), 16, min(row.context - 512, 65536), "单次输出")
    if row.enabled and not network.configured(row):
        raise Error("启用前请在服务器上绑定相同的 Base URL 与密钥，或先保存停用配置。")
    if row.default:
        others.filter(default=True).update(default=False, updated=timezone.now())
    reset = bool(row.pk and previous != (row.base_url, row.provider, row.name, row.protocol))
    row.save()
    if reset:
        row.grant_set.clear()
    Usage.objects.filter(model=row, status="running").update(status="revoked", finished=timezone.now())
    audit(request.user, "tutor.model", f"model={row.pk} enabled={row.enabled} reset={reset}")
    return {"model": describe(row), "reset": reset}


@api("POST", staff=True)
@transaction.atomic
def save_limits(request):
    site = meter.site_limits(lock=True)
    meter.set_limits(site, request.data)
    site.save()
    audit(request.user, "tutor.site")
    return {"site": meter.read_limits(site)}


@api("POST", staff=True)
@transaction.atomic
def save_grant(request):
    data = request.data
    meter.site_limits(lock=True)
    user = get_user_model().objects.get(pk=check_int(data.get("user")))
    selected = ids(data.get("models", []), 100)
    if Model.objects.filter(pk__in=selected).count() != len(selected):
        raise Error("找不到所选模型。")
    grant, _ = Grant.objects.select_for_update().get_or_create(user=user)
    grant.enabled = flag(data, "enabled")
    if grant.enabled and (not user.is_active or not selected):
        raise Error("请启用账号并至少选择一个可授权模型。")
    meter.set_limits(grant, data)
    grant.save()
    grant.allowed.set(selected)
    meter.cancel_all(user)
    audit(request.user, "tutor.grant", f"user={user.pk} enabled={grant.enabled}")
    return {"ok": True}


@api("POST", staff=True)
def probe(request):
    data = request.data
    if not flag(data, "confirmed"):
        raise Error("请先确认测试内容、服务地址和用量。")
    purpose = choice(data.get("purpose"), ("probe", "quality"))
    with transaction.atomic():
        guard_ai(request.user, "map", "probe")
        row = Model.objects.get(pk=check_int(data.get("model")))
        if data.get("updated") != row.updated.isoformat():
            raise Error("模型配置已变化，请刷新后重新确认。", 409, "stale")
        if not network.configured(row):
            raise Error("未找到与该地址匹配的服务端密钥。")
        messages = [
            {
                "role": "system",
                "content": teaching.prompt("full") if purpose == "quality" else "按要求简短作答。",
            },
            {"role": "user", "content": QUALITY if purpose == "quality" else PROBE},
        ]
        output = row.output if purpose == "quality" else min(row.output, 64)
        size = consent.token_bound(messages) + output
        if size > row.context:
            raise Error("教学样例超出当前上下文预算，请核对模型配置。")
        usage = meter.reserve(request.user, row, uid(data.get("requestId")), size, purpose=purpose)
    actual, status, answer = None, "interrupted", ""
    try:
        call = network.ProviderCall(row, messages, limit=output)
        with closing(call.events()) as events:
            for item in events:
                allowed(usage, request.user, request.session.session_key, "map", "probe")
                if type(item) is int:
                    actual = item
                elif isinstance(item, str):
                    answer += item
        no_secret(answer)
        status = "done"
    except Failure as exc:
        status = exc.code
    except Error:
        status = "blocked"
    finally:
        with transaction.atomic():
            settled = meter.settle(usage, status, actual)
            audit(request.user, "tutor.probe", f"model={row.pk} status={settled.status}")
    if settled.status != "done":
        raise Error(str(Failure(settled.status)), 502, settled.status)
    return {
        "tokens": settled.tokens,
        "estimated": settled.estimated,
        "answer": answer,
        "steps": len(teaching.parts(answer)) if purpose == "quality" else None,
        "checks": quality_checks(answer) if purpose == "quality" else [],
    }
