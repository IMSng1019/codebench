"""Recognise identities and import a user's own material. No network client here."""

import base64
import binascii
import hashlib
import io
import re
import uuid
from urllib.parse import quote, unquote, urlsplit

from django.db import transaction
from django.http import HttpResponse
from PIL import Image, UnidentifiedImageError

from curriculum import EXTERNAL, LESSONS, PROBLEMS
from runner.protocol import Invalid, validate_cases

from .http import Error, api, check_int, check_string
from .models import Illustration, PersonalProblem, Statement
from .policy import study_allowed

INDEX = {entry["id"]: entry for entry in EXTERNAL}
PART = r"[\w-][\w.-]{0,63}"
CF = r"([1-9][0-9]{0,8})/([A-Za-z][A-Za-z0-9]{0,7})"


def school_key(domain, pid):
    if not isinstance(domain, str) or not isinstance(pid, str):
        raise Error("请填写有效的域与题号。")
    if not re.fullmatch(PART, pid) or domain and not re.fullmatch(PART, domain):
        raise Error("请核对校站域和题号，不能包含路径或特殊字符。")
    key = f"oj7:{domain}:{pid}"
    url = (
        "https://www.oj7.cn"
        + ("/d/" + quote(domain, safe="") if domain else "")
        + "/p/"
        + quote(pid, safe="")
    )
    return {"id": key, "platform": "oj7", "title": pid, "domain": domain, "pid": pid, "url": url}


def _official(key):
    if re.fullmatch(r"P[1-9][0-9]{0,8}", key):
        platform, url = "luogu", "https://www.luogu.com.cn/problem/" + key
    elif re.fullmatch(CF, key):
        platform, url = "cf", "https://codeforces.com/problemset/problem/" + key
    else:
        raise Error("请核对题号。")
    return {"id": key, "platform": platform, "title": INDEX.get(key, {}).get("title", key), "url": url}


def identify(raw):
    value = check_string(raw, 2048, name="原题").strip()
    if re.fullmatch(r"[Pp][1-9]\d{0,8}", value):
        return _official(value.upper())
    match = re.fullmatch(
        r"(?:CF\s*)?([1-9][0-9]{0,8})\s*/?\s*([a-z][a-z0-9]{0,7})", value, re.I | re.ASCII
    )
    if match:
        return _official(f"{match[1]}/{match[2].upper()}")
    if value.startswith("oj7:") and value.count(":") == 2:
        return school_key(*value.split(":")[1:])
    if "\\" in value or any(ord(c) < 32 for c in value):
        raise Error("链接不合法。")
    if "://" not in value:
        value = "https://" + value
    try:
        parts = urlsplit(value)
        host = parts.netloc.lower()
        path = unquote(parts.path, errors="strict").removesuffix("/")
    except ValueError as exc:
        raise Error("链接不合法。") from exc
    if parts.scheme != "https" or re.search(r"%2f|%5c", parts.path, re.I):
        raise Error("只接受安全的原题链接。")
    if host in ("www.luogu.com.cn", "luogu.com.cn"):
        match = re.fullmatch(r"/problem/([Pp][1-9][0-9]{0,8})", path)
        if match:
            return _official(match[1].upper())
    if host in ("codeforces.com", "www.codeforces.com"):
        match = re.fullmatch(r"/problemset/problem/" + CF, path) or re.fullmatch(
            r"/contest/([1-9][0-9]{0,8})/problem/([A-Za-z][a-zA-Z0-9]{0,7})", path
        )
        if match:
            return _official(match[1] + "/" + match[2].upper())
    if host in ("oj7.cn", "www.oj7.cn"):
        match = re.fullmatch(rf"(?:/d/({PART}))?/p/({PART})", path)
        if match:
            return school_key(match[1] or "", match[2])
    raise Error("未识别为支持的原题。可以手填校站域、题号，或核对后另存为私有题。", 400, "unknown")


def _title(row):
    return {
        "id": row.problem_id,
        "platform": row.platform,
        "title": row.title,
        "url": row.url,
        "revision": row.revision,
        "status": "已载入" if row.revision else ("仅有链接" if row.url else "需补充题面"),
    }


def meta(user, ref):
    if ref in PROBLEMS:
        problem = PROBLEMS[ref]
        return {
            "id": ref,
            "title": problem["title"],
            "platform": "local",
            "status": "已载入",
            "url": "",
        }
    row = PersonalProblem.objects.filter(user=user, problem_id=ref).first()
    if row:
        return _title(row)
    if ref in INDEX:
        return {**identify(ref), "status": "仅有链接", "revision": 0}
    raise Error("找不到这道题。", 404)


def statement_for(user, ref, blind=False):
    info = meta(user, ref)
    body = {}
    if ref in PROBLEMS:
        problem = PROBLEMS[ref]
        body = {
            k: problem[k]
            for k in (
                "statement",
                "constraints",
                "input",
                "output",
                "samples",
                "kind",
                "minutes",
                "version",
            )
        }
        if problem["quiz"]:
            body["quiz"] = {k: problem["quiz"][k] for k in ("question", "options")}
        if not blind:
            body.update({k: problem[k] for k in ("lesson", "skills", "independent", "prerequisites")})
        else:
            body["samples"] = [
                {k: s[k] for k in ("name", "input", "expected")} for s in body["samples"]
            ]
    else:
        row = PersonalProblem.objects.filter(user=user, problem_id=ref).first()
        if row and row.revision:
            body = row.statements.get(user=user, version=row.revision).content.copy()
        if not blind:
            body["skills"] = row.skills if row else INDEX.get(ref, {}).get("skills", [])
    return {
        "kind": "code",
        "statement": "",
        "constraints": "",
        "input": "",
        "output": "",
        "samples": [],
        **info,
        **body,
    }


def _heading(line, examples):
    line = re.sub(r"^#{1,6}\s*", "", line.strip()).strip(" ：:*").lower()
    if len(line) > 80:
        return None
    if re.fullmatch(r"(?:examples?|samples?|样例|示例|输入输出样例)\s*#?\s*\d*", line):
        return "examples"
    if re.fullmatch(
        r"(?:题[目意]*描述|题目背景|描述|problem(?: statement| description)?|description|statement)",
        line,
    ):
        return "statement"
    if re.fullmatch(r"(?:数据范围(?:与提示)?|约束(?:条件)?|constraints?|数据限制|范围|limits?)", line):
        return "constraints"
    if re.fullmatch(r"(?:样例说明|提示|说明|explanations?|notes?)\s*\d*", line):
        return "note"
    match = re.fullmatch(
        r"(?:(样例|示例|sample|example)\s*#?\s*\d*\s*)?(输入|输出|input|output)"
        r"(?:\s*(?:格式|说明|描述|specification|format))?\s*(样例|示例)?\s*#?\s*(\d*)",
        line,
    )
    if match:
        side = "input" if match[2] in ("input", "输入") else "output"
        if examples or match[1] or match[3] or match[4]:
            return side + "_case"
        return side
    return None


def parse_statement(raw):
    text = check_string(raw, 300_000, empty=True, name="原文").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    title = ""
    if lines and re.match(r"^#\s+.", lines[0]) and not _heading(lines[0], False):
        title = lines.pop(0).lstrip("# ")[:180]
    parts = {"statement": [], "input": [], "output": [], "constraints": [], "note": []}
    samples = {"input_case": [], "output_case": []}
    examples, fenced, section = False, False, "statement"
    buf = []

    def flush():
        content = "\n".join(buf).strip("\n")
        if section in samples:
            samples[section].append(content + "\n" if content else "")
        elif content and section in parts:
            parts[section].append(content)
        buf.clear()

    for line in lines:
        if re.match(r"^\s*(?:~~~|" + chr(96) * 3 + r")", line):
            fenced = not fenced
            if section not in samples:
                buf.append(line)
            continue
        kind = None if fenced else _heading(line, examples)
        if kind:
            flush()
            if kind == "examples" or kind in samples:
                examples = True
            section = kind
        else:
            buf.append(line)
    flush()
    left, right = samples.values()
    data = {k: "\n\n".join(v) for k, v in parts.items()}
    if not data["statement"] and not any(parts.values()):
        data["statement"] = text
    if data.pop("note"):
        data["statement"] += "\n\n" + "\n".join(parts["note"])
    data["samples"] = [
        {
            "name": f"样例 {i + 1}",
            "input": left[i] if i < len(left) else "",
            "expected": right[i] if i < len(right) else None,
        }
        for i in range(max(len(left), len(right)))
    ]
    return {"title": title, "content": data, "unpaired": len(left) != len(right), "raw": text}


def check_content(data):
    if not isinstance(data, dict):
        raise Error("请填写题面。")
    result = {
        k: check_string(data.get(k, ""), 300_000, empty=True, name="题面")
        for k in ("statement", "input", "output", "constraints")
    }
    if sum(map(len, result.values())) > 350_000:
        raise Error("分区后题面过大。")
    try:
        result["samples"] = validate_cases(data.get("samples", []), empty=True)
    except Invalid as exc:
        raise Error(str(exc)) from exc
    return result


@api("GET")
def bank(request):
    study_allowed(request.user)
    return {
        "local": [
            {
                **meta(request.user, k),
                **{
                    name: v[name]
                    for name in ("minutes", "kind", "version", "skills", "independent", "lesson")
                },
            }
            for k, v in PROBLEMS.items()
        ],
        "external": EXTERNAL,
        "private": [
            {**_title(p), "skills": p.skills}
            for p in PersonalProblem.objects.filter(user=request.user).order_by("-updated_at")
        ],
    }


@api("POST")
def preview(request):
    study_allowed(request.user)
    data = request.data
    if "raw" in data:
        return parse_statement(data["raw"])
    obj = (
        school_key(data.get("domain", ""), data["pid"])
        if "pid" in data
        else identify(data.get("rawId"))
    )
    row = PersonalProblem.objects.filter(user=request.user, problem_id=obj["id"]).first()
    if row:
        obj.update(_title(row))
    return obj


@api("POST")
@transaction.atomic
def create_problem(request):
    study_allowed(request.user)
    data = request.data
    kind = data.get("mode", "link")
    if kind in ("blank", "private"):
        key = kind + ":" + uuid.uuid4().hex
        info = {
            "id": key,
            "url": "",
            "platform": kind,
            "title": "空白草稿" if kind == "blank" else "自定义练习",
        }
    elif kind == "school":
        info = school_key(data.get("domain", ""), data.get("pid"))
    else:
        info = identify(data.get("rawId"))
    key = info["id"]
    title = check_string(data.get("title") or info["title"], 180, name="标题")
    skills = data.get("skills", INDEX.get(key, {}).get("skills", []))
    if (
        not isinstance(skills, list)
        or len(skills) > 24
        or any(not isinstance(s, str) or s not in LESSONS for s in skills)
    ):
        raise Error("请选择已有的知识点。")
    row, _ = PersonalProblem.objects.get_or_create(
        user=request.user,
        problem_id=key,
        defaults={
            "platform": info["platform"],
            "url": info["url"],
            "title": title,
            "skills": skills,
        },
    )
    return _title(row)


@api("GET", "POST")
@transaction.atomic
def statements(request):
    study_allowed(request.user)
    data = request.data if request.method == "POST" else request.GET
    ref = check_string(data.get("ref"), 240)
    row = PersonalProblem.objects.get(user=request.user, problem_id=ref)
    if request.method == "GET":
        revs = row.statements.filter(user=request.user).order_by("-version")
        v = str(data.get("version", row.revision))
        if not v.isascii() or not v.isdigit() or len(v) > 9:
            raise Error("版本号无效。")
        current = revs.get(version=int(v)) if row.revision else None
        return {
            **_title(row),
            "skills": row.skills,
            "versions": list(revs.values("version", "created_at")),
            "original": current.original if current else "",
            "content": current.content if current else {},
        }
    if check_int(data.get("revision"), 0) != row.revision:
        raise Error("题面已在其他页面更新，请先重新载入。", 409, "conflict")
    content = check_content(data.get("content"))
    original = check_string(data.get("original", ""), 300_000, empty=True)
    row.title = check_string(data.get("title", row.title), 180)
    skills = data.get("skills", row.skills)
    if (
        not isinstance(skills, list)
        or len(skills) > 24
        or any(not isinstance(s, str) or s not in LESSONS for s in skills)
    ):
        raise Error("请选择已有的知识点。")
    row.skills = list(dict.fromkeys(skills))
    row.revision += 1
    row.save()
    Statement.objects.create(
        user=request.user, problem=row, version=row.revision, content=content, original=original
    )
    return _title(row)


def clean_image(raw):
    try:
        data = base64.b64decode(check_string(raw, 3_000_000), validate=True)
        with Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as src:
            if (
                src.width * src.height > 6_000_000
                or max(src.size) > 6000
                or getattr(src, "is_animated", False)
            ):
                raise Error("插图过大或为动图。")
            image = src.convert("RGBA")
            image.info.clear()
            buf = io.BytesIO()
            image.save(buf, "PNG")
    except (
        binascii.Error,
        ValueError,
        OSError,
        UnidentifiedImageError,
        Image.DecompressionBombError,
    ) as exc:
        raise Error("请上传有效的静态 PNG、JPEG 或 WebP 图片。") from exc
    if buf.tell() > 3_000_000:
        raise Error("解码后的图片超过 3 MB，请降低分辨率。")
    return buf.getvalue()


@api("POST")
def upload(request):
    study_allowed(request.user)
    data = clean_image(request.data.get("image"))
    digest = hashlib.sha256(data).hexdigest()
    row, _ = Illustration.objects.get_or_create(
        user=request.user, digest=digest, defaults={"data": data}
    )
    return {"url": f"/api/images/{row.pk}"}


@api("GET")
def image(request, key):
    picture = Illustration.objects.get(user=request.user, pk=key)
    return HttpResponse(picture.data, content_type="image/png")
