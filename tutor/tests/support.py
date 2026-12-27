"""Synthetic provider replies belong in tests only."""

import json
import os
from contextlib import contextmanager
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase

from core.models import Snapshot, Workspace
from tutor.models import Grant, Model, Thread

BASE = "https://models.example.org/gateway/v1"
KEY = "example-only-secret-not-a-real-key"
CODE = """#include <iostream>
using namespace std;
int n, q, a[200010], s[200010];
int main() {
    cin >> n >> q;
    for (int i=1;i<=n;i++) cin >> a[i];
    for (int i=2;i<=n;i++) s[i]=s[i-1]+(a[i]<a[i-1]);
    while(q--) {
        int l,r; cin >> l >> r;
        cout << s[r] - s[l-1] << '\\n'; // 每个询问一行
    }
}
"""
FIXED = CODE.replace("s[r] - s[l-1]", "s[r] - s[l]")
EXPLANATION = r"""## 1 分析我的代码
s 按后一天记降温，预处理思路正确。耗时 O(n+q)，额外空间 O(n)。手推 [4,5]，预期 0，你的表达式包含第 3 天到第 4 天，得到 1。
## 2 在我的写法上做最小改动
[行:main.cpp:10] 去掉跨越左端的一对。复测 [4,5]、[3,3]、[1,5]，手推预期依次 0、0、2，尚未运行。
```cb-patch
{"file":"main.cpp","line":10,"old":"s[r] - s[l-1]","new":"s[r] - s[l]","why":"剔除区间左边界之外的相邻对。"}
```
```cb-case
{"input":"2 1\n0 -1\n2 2\n","expected":"0\n"}
```
## 3 给出正确解法
复用修正版。相邻对终点的合法范围是 l+1 到 r，恰好需要 s[r] - s[l]。
## 4 如何想到、如何写出来
先手算单日有几个相邻对，再写出后一天的合法范围。预处理从第二天开始，按变化计数。
## 5 推荐下一道题
[题:segments] [题:不存在的内容] [题:313/B] [题:segments]
https://untrusted.example.org
"""


def post(client, path, **data):
    return client.post(f"/api/tutor/{path}", data, content_type="application/json")


def get(client, path):
    return client.get(f"/api/tutor/{path}")


def decoded(response):
    return [json.loads(raw.decode().removeprefix("data: ")) for raw in response.streaming_content]


@contextmanager
def provider(*items):
    observed = []

    def fake(call):
        observed.append(json.loads(call.payload))
        for item in items:
            if isinstance(item, Exception):
                raise item
            yield item

    with patch("tutor.network.ProviderCall.events", fake):
        yield observed


def grant_model(user):
    model = Model.objects.create(
        provider="测试服务",
        name="tutor-a",
        key_ref="PUBLIC",
        base_url=BASE,
        enabled=True,
        default=True,
    )
    grant = Grant.objects.create(user=user, enabled=True)
    grant.allowed.set([model])
    return model, grant


class TutorCase(TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(os.environ, {"CB_AI_PUBLIC_KEY": KEY, "CB_AI_PUBLIC_BASE_URL": BASE})
        )
        self.user = User.objects.create_user("alice")
        self.other_user = User.objects.create_user("bob")
        self.admin_user = User.objects.create_user("staff", is_staff=True)
        self.client.force_login(self.user)
        self.other = Client()
        self.other.force_login(self.other_user)
        self.admin = Client()
        self.admin.force_login(self.admin_user)
        self.model, self.grant = grant_model(self.user)
        self.thread = Thread.objects.create(
            user=self.user, scope="problem", subject="cooling", title="降温"
        )
        self.workspace = Workspace.objects.create(user=self.user, problem_id="cooling", head=1)
        self.snapshot = Snapshot.objects.create(
            user=self.user,
            workspace=self.workspace,
            version=1,
            language="cpp17",
            files={"main.cpp": CODE, "unused.cpp": "DO NOT SEND", "data.in": "HIDDEN 1"},
            targets=[
                {
                    "id": "main",
                    "entry": "main.cpp",
                    "role": "main",
                    "language": "cpp17",
                    "sources": ["main.cpp"],
                }
            ],
        )

    def approved(self, **kwargs):
        data = {
            "thread": self.thread.pk,
            "model": self.model.pk,
            "mode": "full",
            "question": "错在哪了",
        } | kwargs
        response = post(self.client, "preview", **data)
        self.assertEqual(response.status_code, 200, response.content)
        return data | {"ticket": response.json()["ticket"]}

    def start(self, **kwargs):
        data = self.approved(**kwargs)
        response = post(self.client, "send", **data)
        if not response.streaming:
            self.fail(response.content)
        self.assertEqual(response["X-Accel-Buffering"], "no")
        return response

    def turn(self, **kwargs):
        with provider(EXPLANATION[:80], EXPLANATION[80:], 137):
            events = decoded(self.start(**kwargs))
        self.assertEqual(events[-1]["status"], "done", events)
        return events[0]["turn"]
