"""Synthetic plain-text contract regressions. No expected reply is served to users."""

import uuid

from core.models import Attempt, Notebook, Snapshot
from tutor.admin_api import quality_checks
from tutor.patching import edits, replace
from tutor.protocol import Failure
from tutor.teaching import check_mode, parts

from .support import CODE, EXPLANATION, FIXED, TutorCase, decoded, get, post, provider


class FiveStepScenarios(TutorCase):
    def documented(self, reply, **kwargs):
        with provider(reply, 92):
            result = decoded(self.start(**kwargs))
        self.assertEqual(result[-1]["status"], "done")
        return get(self.client, f"threads/{self.thread.pk}").json()["turns"][-1]

    def test_correct_code_is_not_changed(self):
        self.snapshot.files["main.cpp"] = FIXED
        self.snapshot.save(update_fields=["files"])
        message = """## 1 分析我的代码
截至当天的累计降温次数正确，时间 O(n+q)，空间 O(n)。
## 2 在我的写法上做最小改动
无需修改。建议再手算首日与末日两个单点。
## 3 给出正确解法
复用现有代码。后一天的编号应属于 l+1 到 r。
## 4 如何想到、如何写出来
先写出所有相邻对，再把每一对交给后一天计数。
## 5 推荐下一道题
[题:segments]"""
        result = self.documented(message, snapshotId=self.snapshot.id, files=["main.cpp"])
        self.assertIn("无需修改", result["steps"][1])
        self.assertEqual(result["changes"], [])
        self.assertEqual(Snapshot.objects.get().files["main.cpp"], FIXED)

    def test_unsafe_full_replacement_not_inferred_from_code_block(self):
        reply = """## 1 分析我的代码
每个区间直接遍历，最大访问 400 亿次，算法需要变化。
## 2 在我的写法上做最小改动
不能依靠微调，保留输入输出和编号，增加累计数组。
## 3 给出正确解法
预处理后用差值回答。
```cpp
int main() {}
```
## 4 如何想到、如何写出来
从两段重叠的查询开始，找重复计算。
## 5 推荐下一道题
[题:segments]"""
        result = self.documented(reply, snapshotId=self.snapshot.id, files=["main.cpp"])
        self.assertEqual(result["changes"], [])
        self.assertIn("400 亿", result["steps"][0])
        self.assertIn("不能依靠微调", result["steps"][1])

    def test_no_code_offers_guidance_without_patch_permission(self):
        reply = """## 1 分析我的代码
尚无代码可分析或修改。
## 2 在我的写法上做最小改动
先声明数组，读入天数、查询数与温度，暂时不做优化。
## 3 给出正确解法
对相邻下降作标记，记录到每天为止的累计次数。
## 4 如何想到、如何写出来
单天内没有相邻对，先写出最简单的查询。
## 5 推荐下一道题
[题:segments]"""
        result = self.documented(reply, question="只有题意，暂时没思路。")
        self.assertEqual(result["changes"], [])
        self.assertIsNone(result["snapshotId"])
        self.assertIn("尚无代码", result["steps"][0])
        self.assertEqual(result["level"], 6)

    def test_missing_conditions_only_asks_necessary_question(self):
        result = self.documented(
            "缺少题面中的数据规模。请补充 n 与 q 的上限。", question="请帮我估复杂度。"
        )
        self.assertEqual(result["level"], 0)
        self.assertEqual(result["steps"], [])
        self.assertFalse(Attempt.objects.exists())

    def test_plain_language_replacement_needs_unique_literal(self):
        reply = "把 `s[r] - s[l-1]` 改成 `s[r] - s[l]`，只去掉跨入左端的一对。"
        files = {"main.cpp": CODE}
        found, rejected = edits(reply, files)
        self.assertEqual((len(found), rejected), (1, 0))
        self.assertEqual(replace(files, found, [1]), {"main.cpp": FIXED})
        self.assertFalse(edits("不要" + reply, files)[0])
        self.assertFalse(edits(reply, files | {"copy.cpp": CODE})[0])
        self.assertFalse(edits(reply, {"main.cpp": CODE + CODE})[0])
        self.assertFalse(edits(reply, {"main.cpp": FIXED})[0])

    def test_semantic_fixture_and_admin_probe_are_separate_from_student_history(self):
        sample = EXPLANATION.replace("[题:不存在的内容] [题:313/B]", "[题:library]")
        checks = quality_checks(sample)
        self.assertTrue(all(c["found"] for c in checks), checks)
        self.assertFalse(quality_checks(EXPLANATION)[-1]["found"])
        self.assertFalse(quality_checks(sample.replace('"line":10', '"line":1'))[3]["found"])
        with provider(sample, 85) as calls:
            reply = post(
                self.admin,
                "admin/probe",
                confirmed=True,
                purpose="quality",
                model=self.model.pk,
                updated=self.model.updated.isoformat(),
                requestId=str(uuid.uuid4()),
            )
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertEqual(reply.json()["checks"], checks)
        self.assertIn("记录仪", str(calls))
        self.assertEqual(self.thread.turns.count(), 0)
        self.assertEqual(Snapshot.objects.count(), 1)

    def test_mode_bounds_and_code_fence_headers(self):
        for mode, hint, bad in (
            ("meaning", 1, "对这个区间做前缀和。"),
            ("hint", 1, "答案为 3。"),
            ("hint", 2, "```cpp\nint main(){}\n```"),
            ("hint", 3, "#include <cstdio>"),
        ):
            with self.assertRaises(Failure):
                check_mode(bad, mode, hint)
        check_mode("问问自己单日能不能找到相邻两天。", "hint", 1)
        check_mode("一对相邻天用后一天的编号表示。", "hint", 2)
        check_mode("从第 2 天起扫描，若发生降温就递增累计值。", "hint", 3)
        self.assertEqual(parts("```cpp\n## 1 分析我的代码\n```"), [])
        self.assertEqual(len(parts(EXPLANATION.replace("## 1 ", "### 第一步 · "))), 5)

    def test_note_and_template_only_after_confirmation(self):
        pk = self.turn(snapshotId=self.snapshot.pk, files=["main.cpp"])
        path = f"turns/{pk}"
        for category in ("note", "template"):
            args = {
                "action": "save",
                "category": category,
                "body": "只保留选中的一段。",
                "title": "边界判断",
            }
            self.assertEqual(post(self.client, path, **args).status_code, 400)
            self.assertEqual(post(self.client, path, **args, confirmed=True).status_code, 200)
        self.assertEqual(Notebook.objects.filter(user=self.user, snapshot=self.snapshot).count(), 2)
        self.assertEqual(Notebook.objects.exclude(user=self.user).count(), 0)
