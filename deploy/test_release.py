"""HTTPS smoke exercise exclusively for a disposable localhost Compose project.

Uses the exported public CA certificate as its own trust store. Do not add this
certificate to the OS or weaken TLS verification. No runtime or personal accounts.
"""

import argparse
import base64
import http.client
import json
import ssl
from http.cookies import SimpleCookie
from pathlib import Path

HOST = "localhost"
PORT = 18443
ORIGIN = f"https://{HOST}:{PORT}"
ROOT = Path(__file__).resolve().parent.parent / ".private"


def verify():
    args = argparse.ArgumentParser()
    args.add_argument("--read-back", action="store_true")
    read = args.parse_args().read_back
    client = http.client.HTTPConnection(HOST, 18480, timeout=10)
    client.request("GET", "/healthz")
    response = client.getresponse()
    assert response.status in (301, 308) and response.headers["location"] == ORIGIN + "/healthz", (
        response.status
    )
    response.read()
    client.close()
    ctx = ssl.create_default_context(cafile=str(ROOT / "compose-ca.crt"))
    jar = SimpleCookie()

    def request(path, data=None, expected=200, token=True):
        remote = http.client.HTTPSConnection(HOST, PORT, timeout=20, context=ctx)
        try:
            headers = {"Cookie": "; ".join(k + "=" + c.value for k, c in jar.items())}
            if data is not None:
                headers.update({"Origin": ORIGIN, "Content-Type": "application/json"})
                if token:
                    headers["X-CSRFToken"] = jar["__Host-cbcsrf"].value
            remote.request(
                "GET" if data is None else "POST",
                path,
                body=None if data is None else json.dumps(data).encode("utf8"),
                headers=headers,
            )
            res = remote.getresponse()
            body = res.read()
            if res.status != expected:
                raise AssertionError((path, res.status, res.headers.get("content-type")))
            if path.startswith("/api/"):
                assert "no-store" in res.headers["cache-control"]
                assert "default-src 'self'" in res.headers["content-security-policy"]
                assert "max-age=31536000" in res.headers["strict-transport-security"]
            for entry in res.headers.get_all("set-cookie", []):
                jar.load(entry)
            return (
                json.loads(body) if "application/json" in res.headers.get("Content-Type", "") else body
            )
        finally:
            remote.close()

    assert request("/healthz")["status"] == "ok"
    assert b"/assets/" in request("/")
    assert request("/api/session")["user"] is None
    assert request("/api/auth/login", {}, expected=403, token=False)["code"] == "csrf"
    login = request(
        "/api/auth/login",
        {"username": "local-smoke", "password": (ROOT / "compose-smoke.key").read_text().strip()},
    )
    assert login["user"]["staff"]
    session = jar["__Host-cbs"]
    assert session["secure"] and session["httponly"] and session["samesite"].lower() == "strict"
    assert len(request("/api/catalog")["lessons"]) >= 54
    assert not request("/api/runs/status")["available"]
    ref = "P8218"
    if not read:
        # Compatible with rc.1 so an upgrade rehearsal can seed the old reader first.
        lesson = request("/api/lesson", {"ref": "prefix"})
        request(
            "/api/lesson/step",
            {
                "ref": "prefix",
                "step": 1,
                "prediction": "7 本",
                "revision": lesson.get("progressRevision", 0),
            },
        )
        request("/api/problems/create", {"rawId": ref})
        image = request(
            "/api/images",
            {
                "image": base64.b64encode(
                    base64.b64decode(
                        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
                    )
                ).decode()
            },
        )
        request(
            "/api/problems/statement",
            {
                "ref": ref,
                "original": "随站恢复验证",
                "revision": 0,
                "content": {
                    "statement": "![插图](" + image["url"] + ")",
                    "samples": [{"name": "回放", "input": "1", "expected": "1"}],
                },
            },
        )
        snap = request("/api/workspaces/open", {"ref": ref})["snapshot"]
        snap["files"]["main.cpp"] = '// smoke draft\n#include "common.hpp"\nint main(){}'
        snap["files"]["common.hpp"] = "#pragma once"
        snap["targets"][0]["sources"].append("common.hpp")
        version = request("/api/workspaces/save", snap)
        request(
            "/api/notebook",
            {
                "category": "note",
                "ref": ref,
                "title": "备份演练",
                "snapshot": version["id"],
                "body": "先检查边界",
            },
        )
        request(
            "/api/attempts/finish",
            {"id": snap["attempt"], "reflection": "先核对范围", "external": "WA", "cause": "boundary"},
        )
    answer = request("/api/problems/statement?ref=" + ref)
    assert answer["original"] == "随站恢复验证"
    link = answer["content"]["statement"].split("](")[1][:-1]
    assert request(link).startswith(b"\x89PNG")
    notes = request("/api/notebook")["items"]
    assert notes[0]["body"] == "先检查边界"
    restored = request("/api/snapshots/" + str(notes[0]["snapshot"]))
    assert "smoke draft" in restored["files"]["main.cpp"]
    assert restored["files"]["common.hpp"] == "#pragma once"
    assert restored["cases"][0]["expected"] == "1"
    assert any(r["reflection"] == "先核对范围" for r in request("/api/dashboard")["records"])
    restored_lesson = request("/api/lesson", {"ref": "prefix", "remember": False})
    assert restored_lesson["progress"]["prediction"] == "7 本"
    assert restored_lesson["progress"]["step"] == 1
    if read and "intro" in restored_lesson:
        skill = request("/api/dashboard?compact=1")["skills"]["prefix"]
        assert skill["lessonDone"] and skill["marked"]
        assert not (skill["checked"] or skill["mastered"] or skill["independent"])
    request("/api/auth/logout", {})
    request("/api/notebook", expected=401)
    print(
        "HTTPS verified: CA, redirect, CSRF, login cookie, catalog, offline runner, project, image, statement, notes, attempt, lesson draft, logout."
    )


if __name__ == "__main__":
    verify()
