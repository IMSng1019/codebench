from datetime import timedelta

from django.utils import timezone

from core.models import Attempt, Contest, Device, Evidence, Notebook, Plan
from tutor.meter import cancel_all
from tutor.models import Grant, Thread, Turn, Usage
from tutor.protocol import Failure
from tutor.teaching import help_level, parts

from .support import CODE, EXPLANATION, KEY, TutorCase, decoded, get, post, provider


class TeacherTests(TutorCase):
    def test_five_steps_data_and_real_help(self):
        self.assertEqual(len(parts(EXPLANATION)), 5)
        with provider(EXPLANATION[:50], EXPLANATION[50:], 137) as observed:
            events = decoded(self.start(snapshotId=self.snapshot.pk, files=["main.cpp"]))
        self.assertEqual(events[0]["type"], "start")
        self.assertEqual(events[-1]["status"], "done")
        self.assertEqual(events[-1]["level"], 6)
        self.assertEqual(Attempt.objects.get().help_level, 6)
        self.assertNotIn("DO NOT SEND", str(observed))
        self.assertNotIn("HIDDEN 1", str(observed))
        self.assertIn("s[r] - s[l-1]", str(observed))
        self.assertNotIn(KEY, str(observed) + str(events))
        self.assertNotIn("tools", observed[0])
        turn = get(self.client, f"threads/{self.thread.pk}").json()["turns"][0]
        self.assertEqual(len(turn["steps"]), 5)
        self.assertIn("O(n+q)", turn["steps"][0])
        self.assertIn("l+1", turn["steps"][2])
        self.assertEqual(turn["cases"][0], {"input": "2 1\n0 -1\n2 2\n", "expected": "0\n"})
        self.assertEqual(turn["changes"][0]["old"], "s[r] - s[l-1]")
        self.assertEqual([r["id"] for r in turn["recommendations"][:2]], ["segments", "313/B"])
        self.assertNotIn("不存在的内容", str(turn))
        self.assertNotIn("https://untrusted", str(turn))
        self.assertFalse(Plan.objects.exists())
        self.assertFalse(Evidence.objects.exists())
        self.assertFalse(Notebook.objects.exists())

    def test_choices_review_and_plan_need_user_approval(self):
        turn = self.turn()
        path = f"turns/{turn}"
        self.assertEqual(post(self.client, path, action="plan", problem="segments").status_code, 400)
        self.assertEqual(
            post(
                self.client, path, action="plan", problem="not-a-candidate", confirmed=True
            ).status_code,
            409,
        )
        self.assertFalse(Plan.objects.exists())
        review = dict(
            action="review",
            confirmed=True,
            cause="边界",
            evidence="单日反例",
            next="先画相邻对",
            problem="segments",
        )
        self.assertEqual(post(self.client, path, **review).status_code, 200)
        self.assertEqual(Plan.objects.get().ref, "segments")
        self.assertEqual(Evidence.objects.get().detail["cause"], "边界")
        self.assertIn("先画相邻对", Notebook.objects.get().body)
        post(self.client, path, **review)
        self.assertEqual(Evidence.objects.count(), 1)
        self.assertEqual(Notebook.objects.count(), 1)

    def test_review_after_independent_success_does_not_rewrite_it(self):
        attempt = Attempt.objects.create(
            user=self.user, problem_id="cooling", verified_at=timezone.now()
        )
        self.turn()
        attempt.refresh_from_db()
        self.assertEqual(attempt.help_level, 0)

    def test_issue_only_hint_is_filtered_before_first_delta(self):
        with provider("答案是 s[r]", " - s[l]。"):
            events = decoded(self.start(mode="hint", hint=1))
        self.assertEqual(events[-1]["status"], "guarded")
        self.assertNotIn("s[r]", str(events))
        self.assertEqual(Turn.objects.get().level, 0)
        self.assertFalse(Attempt.objects.exists())
        with provider("单日内能找到相邻的两天吗？") as observed:
            events = decoded(self.start(mode="hint", hint=1))
        self.assertIn("第一级", str(observed))
        self.assertNotIn("前缀和", str(observed))
        self.assertEqual(events[-1]["level"], 2)
        self.assertEqual(Attempt.objects.get().help_level, 2)

    def test_term_help_and_missing_input(self):
        self.assertEqual(help_level("目前缺少题面，请补充数据范围。", "full", 1), 0)
        self.assertEqual(help_level("inclusive 表示含端点。", "term", 1), 1)
        self.assertEqual(help_level("给定思路能用，但需要小心初始化。", "debug", 1), 4)
        self.assertEqual(help_level("从第二项扫描，若下降则记录一次。", "hint", 3), 5)

    def test_no_history_unauthorized_and_no_attachment_leakage(self):
        with provider("我看到私有资料 A-592，关键在于相邻两日。"):
            decoded(
                self.start(
                    mode="rephrase", materials=[{"kind": "statement", "label": "题面", "text": "A-592"}]
                )
            )
        with provider("继续讨论时应核对两天。") as observed:
            decoded(self.start(mode="rephrase", materials=[]))
        self.assertNotIn("A-592", str(observed))
        self.assertNotIn(CODE, str(observed))
        with provider("换个角度看，纸面画出相邻两日。") as observed:
            decoded(self.start(mode="rephrase"))
        self.assertIn("继续讨论", str(observed))
        self.assertNotIn("A-592", str(observed))
        path = f"threads/{self.thread.pk}/edit"
        self.assertEqual(
            post(self.client, path, action="forget", revision=1, confirmed=True).status_code, 200
        )
        with provider("不继承旧资料。") as observed:
            decoded(self.start(mode="rephrase"))
        self.assertNotIn("继续讨论", str(observed))

    def test_cross_account_and_cross_subject(self):
        data = self.approved(snapshotId=self.snapshot.pk, files=["main.cpp"])
        self.assertEqual(get(self.other, f"threads/{self.thread.pk}").status_code, 404)
        self.assertEqual(get(self.admin, f"threads/{self.thread.pk}").status_code, 404)
        self.assertEqual(post(self.other, "send", **data).status_code, 404)
        self.assertEqual(
            post(
                self.other, "options", scope="problem", subject="cooling", snapshotId=self.snapshot.pk
            ).status_code,
            404,
        )
        self.assertEqual(
            post(
                self.client, "options", scope="problem", subject="library", snapshotId=self.snapshot.pk
            ).status_code,
            404,
        )
        other = Thread.objects.create(user=self.user, scope="problem", subject="library", title="借还")
        data["thread"] = other.pk
        self.assertEqual(post(self.client, "send", **data).status_code, 404)
        self.assertFalse(Usage.objects.exists())

    def test_ticket_binds_to_model_code_and_selection(self):
        data = self.approved()
        for altered in (
            {"question": "改动"},
            {"files": ["main.cpp"], "snapshotId": self.snapshot.pk},
            {"materials": [{"kind": "notes", "text": "隐私内容", "label": "笔记"}]},
        ):
            self.assertEqual(post(self.client, "send", **(data | altered)).status_code, 409)
        self.model.name = "alternate"
        self.model.save()
        self.assertEqual(post(self.client, "send", **data).status_code, 409)
        self.assertFalse(Usage.objects.exists())

    def test_reject_secrets_and_untrusted_paths(self):
        data = {
            "thread": self.thread.pk,
            "model": self.model.pk,
            "mode": "full",
            "snapshotId": self.snapshot.pk,
        }
        with provider("不可能到达") as observed:
            for question in ("Authorization: Bearer 12345678", "cookie=foo", "password: p", KEY):
                self.assertEqual(
                    post(self.client, "preview", **data, question=question).status_code, 400
                )
            for path in ("../main.cpp", "unused.hpp", "data.in"):
                self.assertEqual(post(self.client, "preview", **data, files=[path]).status_code, 400)
            self.assertEqual(observed, [])

    def test_persistent_drafts_search_summary_and_compare_and_swap(self):
        path = f"threads/{self.thread.pk}/edit"
        args = dict(action="draft", value="保留这一行", revision=1)
        self.assertEqual(post(self.client, path, **args).status_code, 200)
        self.assertEqual(post(self.client, path, **args).status_code, 409)
        self.assertEqual(
            post(self.client, path, action="summary", value="我试过两种边界", revision=2).status_code,
            200,
        )
        self.assertEqual(get(self.client, f"threads/{self.thread.pk}").json()["draft"], args["value"])
        with provider("我们再从一个单日开始。") as observed:
            decoded(self.start())
        self.assertIn("两种边界", str(observed))
        found = post(self.client, "search", scope="problem", subject="cooling", query="单日").json()
        self.assertEqual(found["threads"][0]["id"], self.thread.pk)
        self.assertEqual(
            post(self.other, "search", scope="problem", subject="cooling", query="单日").json()[
                "threads"
            ],
            [],
        )


class StreamingTests(TutorCase):
    def test_explicit_stop_preserves_partial_and_drops_later_chunks(self):
        with provider("先画出区间内的相邻两天，观察它们的后一天。", "很迟的回答"):
            response = self.start(mode="debug")
            stream = iter(response.streaming_content)
            next(stream)
            self.assertIn("相邻两天", next(stream).decode())
            self.assertEqual(post(self.other, "stop", turn=Turn.objects.get().pk).status_code, 404)
            post(self.client, "stop", turn=Turn.objects.get().pk)
            end = b"".join(stream).decode()
        self.assertNotIn("很迟的回答", end)
        self.assertEqual(Usage.objects.get().status, "cancelled")
        self.assertIn("相邻两天", Turn.objects.get().answer)
        self.assertNotIn("很迟的回答", Turn.objects.get().answer)

    def test_interrupted_stream_preserves_question_usage_and_partial(self):
        with provider("已经返回的片段", Failure("interrupted")):
            events = decoded(self.start())
        self.assertEqual(events[-1]["status"], "interrupted")
        self.assertEqual(Turn.objects.get().question, "错在哪了")
        self.assertEqual(Turn.objects.get().answer, "已经返回的片段")
        self.assertTrue(Usage.objects.get().estimated)
        self.assertGreater(Usage.objects.get().tokens, 4000)

    def test_contest_entered_midstream(self):
        with provider("已经展示", "迟到的讲题" * 1000):
            response = self.start()
            stream = iter(response.streaming_content)
            next(stream)
            next(stream)
            Contest.objects.create(
                user=self.user,
                name="模拟赛",
                mode="official",
                problems=["cooling"],
                rules={},
                ends_at=timezone.now() + timedelta(minutes=30),
            )
            cancel_all(self.user)
            remaining = b"".join(stream).decode()
            self.assertNotIn("迟到的讲题", remaining)
        self.assertEqual(Usage.objects.get().status, "revoked")
        self.assertEqual(Turn.objects.get().answer, "")
        self.assertEqual(get(self.client, f"threads/{self.thread.pk}").status_code, 403)
        self.assertEqual(get(self.client, "memory").status_code, 403)
        self.assertEqual(
            post(self.client, "options", scope="problem", subject="cooling").status_code, 403
        )
        self.assertEqual(post(self.client, "send", thread=self.thread.pk).status_code, 403)

    def test_stream_checks_guard_on_idle_heartbeat(self):
        with provider(None, "不得送达"):
            response = self.start()
            stream = iter(response.streaming_content)
            next(stream)
            Attempt.objects.create(user=self.user, problem_id="cooling", mode="independent")
            remaining = b"".join(stream).decode()
            self.assertNotIn("不得送达", remaining)
        self.assertEqual(Usage.objects.get().status, "revoked")

    def test_opening_panel_and_401_do_not_count_as_help(self):
        self.assertEqual(
            post(self.client, "options", scope="problem", subject="cooling").status_code, 200
        )
        self.assertFalse(Usage.objects.exists())
        with provider(Failure("auth")):
            events = decoded(self.start())
        self.assertEqual(events[-1]["status"], "auth")
        self.assertFalse(Attempt.objects.exists())

    def test_account_and_device_checks(self):
        data = self.approved()
        Grant.objects.update(enabled=False)
        self.assertEqual(post(self.client, "send", **data).status_code, 403)
        Grant.objects.update(enabled=True)
        with provider("不要输出"):
            response = self.start()
            stream = iter(response.streaming_content)
            next(stream)
            Device.objects.filter(user=self.user).delete()
            self.assertNotIn("不要输出", b"".join(stream).decode())
        self.assertEqual(Usage.objects.get().status, "revoked")
