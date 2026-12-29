import base64
import hashlib
import json
import time
from datetime import timedelta
from io import BytesIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from PIL import Image

from core.archive import _make_download, _portable
from core.contests import clean_rules
from core.models import (
    Attempt,
    Contest,
    ContestEvent,
    Evidence,
    Illustration,
    Notebook,
    PersonalProblem,
    Plan,
    Profile,
    Reward,
    Snapshot,
    Statement,
    Workspace,
)
from core.problems import check_content
from core.workspaces import initial, validate_project
from runs.models import Regression
from runs.services import import_data
from tutor.models import Memory, Thread, Turn, Usage

from .test_auth import send
from .test_concurrency import race


class PersonalArchiveTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("student")
        self.other = User.objects.create_user("other", is_staff=True)
        self.client.force_login(self.user)
        self.foreign = Client()
        self.foreign.force_login(self.other)
        self.ws = Workspace.objects.create(user=self.user, head=2, problem_id="library")
        self.profile = Profile.objects.create(
            user=self.user,
            goal="contests",
            prefs={"theme": "dark", "lastTabs": [self.ws.pk]},
            last_kind="problem",
            last_ref="library",
        )
        passed = timezone.now() - timedelta(days=1)
        self.attempt = Attempt.objects.create(
            user=self.user,
            created_at=passed - timedelta(minutes=5),
            mode="practice",
            problem_id="library",
            verified_at=passed,
            status="independent",
            finished_at=passed,
            verified_by="run:fixture",
            skill_ids=["prefix"],
            reflection="保存边界反例",
        )
        for version in (1, 2):
            project = initial(
                "cpp17", '#include "common.hpp"\nint main(){return ' + str(2 - version) + ";}\n"
            )
            project["files"]["common.hpp"] = "#pragma once\n"
            project["targets"][0]["sources"].append("common.hpp")
            project["cases"] = [
                {"name": "空预期", "input": "1\n", "expected": ""},
                {"name": "无预期", "input": "2\n"},
            ]
            self.latest = Snapshot.objects.create(
                user=self.user,
                workspace=self.ws,
                version=version,
                language="cpp17",
                attempt=self.attempt,
                **validate_project(project),
            )
        Evidence.objects.create(
            user=self.user,
            kind="test",
            key="run:fixture",
            ref="library",
            attempt=self.attempt,
            snapshot=self.latest,
            detail={"passed": True},
        )
        Reward.objects.create(
            user=self.user,
            rule="independent",
            amount=10,
            event="independent:library",
            ref="library",
            attempt=self.attempt,
        )
        Plan.objects.create(user=self.user, kind="problem", ref="cooling", pinned=True)
        template = Notebook.objects.create(
            user=self.user,
            category="template",
            title="输入模板",
            body="int n;",
            language="cpp17",
        )
        self.note = Notebook.objects.create(
            user=self.user,
            category="note",
            title="我的边界",
            body="首个端点",
            snapshot=self.latest,
            template=template,
        )
        Notebook.objects.create(
            user=self.other, category="note", title="其他人的私有笔记", body="敏感内容"
        )
        png = BytesIO()
        Image.new("RGB", (2, 2)).save(png, "PNG")
        binary = png.getvalue()
        self.image = Illustration.objects.create(
            user=self.user,
            data=binary,
            digest=hashlib.sha256(binary).hexdigest(),
        )
        personal = PersonalProblem.objects.create(
            user=self.user,
            problem_id="474/B",
            platform="cf",
            title="我的公开题索引",
            url="https://codeforces.com/problemset/problem/474/B",
            revision=1,
        )
        Statement.objects.create(
            user=self.user,
            problem=personal,
            version=1,
            original="授权题面原文",
            content=check_content({"statement": "![图](/api/images/" + str(self.image.pk) + ")"}),
        )
        contest = Contest.objects.create(
            user=self.user,
            name="周末模拟",
            mode="closed",
            problems=["library"],
            rules=clean_rules({}, "closed"),
            created_at=passed - timedelta(hours=1),
            ends_at=passed,
            finished_at=passed,
            focus="library",
        )
        ContestEvent.objects.create(
            user=self.user,
            contest=contest,
            kind="verdict",
            problem_id="library",
            minute=23,
            detail="AC",
        )
        import_data(
            self.user,
            [
                {
                    "kind": "regression",
                    "name": "反例 1",
                    "input": "2 1\n0 -1\n2 2\n",
                    "expected": "0\n",
                    "problem": "cooling",
                    "provenance": {"seed": 101, "failure": "WA"},
                }
            ],
            preview=False,
        )
        origin = Thread.objects.create(
            user=self.user, scope="problem", subject="cooling", title="私有讲题"
        )
        Turn.objects.create(thread=origin, question="教学问题", answer="教学内容", mode="full")
        Memory.objects.create(user=self.user, kind="preference", text="偏好手算小数据", origin=origin)

    def download(self, **kwargs):
        r = send(self.client, "archive/export", **kwargs)
        if not r.streaming:
            self.fail(r.content)
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertIn("no-store", r["Cache-Control"])
        return b"".join(r.streaming_content)

    def upload(self, raw, ticket=None, client=None, *, update=False):
        path = "/api/archive/import?action=" + ("preview" if ticket is None else "merge")
        path += "&settings=" + ("restore" if update else "keep")
        headers = {"HTTP_X_CODEBENCH_PREVIEW": ticket} if ticket is not None else {}
        return (client or self.client).post(
            path, data=raw, content_type="application/octet-stream", **headers
        )

    def restore(self, raw, *, update=False):
        p = self.upload(raw, update=update)
        self.assertEqual(p.status_code, 200, p.content)
        r = self.upload(raw, p.json()["ticket"], update=update)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertFalse(r.json()["preview"])
        return r.json()

    def test_course_checklist_restores_without_reviving_undone_marks(self):
        item = {"ref": "binary", "version": 0}
        self.assertEqual(send(self.client, "lesson/mark", items=[item], done=True).status_code, 200)
        raw = self.download()
        Evidence.objects.filter(user=self.user, kind="completion").delete()
        self.restore(raw)
        self.assertTrue(self.client.get("/api/dashboard").json()["skills"]["binary"]["lessonDone"])
        send(self.client, "lesson/mark", items=[{**item, "version": 1}], done=False)
        self.restore(raw)
        skill = self.client.get("/api/dashboard").json()["skills"]["binary"]
        self.assertFalse(skill["lessonDone"])
        self.assertEqual(skill["markVersion"], 2)
        self.assertEqual(self.upload(raw, client=self.foreign).status_code, 403)

    def test_export_is_readable_owned_and_opt_in(self):
        raw = self.download()
        data = json.loads(raw)["data"]
        self.assertIn("我的边界", raw.decode())
        self.assertNotIn("其他人的私有笔记", raw.decode())
        self.assertNotIn("https://", raw.decode())
        self.assertNotIn("偏好手算小数据", raw.decode())
        self.assertNotIn("私有讲题", raw.decode())
        self.assertNotIn("password", raw.decode())
        self.assertNotIn(self.client.session.session_key, raw.decode())
        self.assertEqual(len(data["fileBodies"]), 3)
        self.assertEqual(len(data["snapshots"]), 2)
        self.assertEqual(data["rewards"][0]["amount"], 10)
        self.assertEqual(base64.b64decode(data["images"][0]["png"]), self.image.data)
        conversation = self.download(chats=True).decode()
        self.assertIn("私有讲题", conversation)
        self.assertNotIn("偏好手算小数据", conversation)
        memories = self.download(memories=True).decode()
        self.assertNotIn("私有讲题", memories)
        self.assertIn("偏好手算小数据", memories)

    def test_preview_does_not_persist_then_restore_foreign_keys_and_scores(self):
        raw = self.download(chats=True, memories=True)
        for model in (
            Profile,
            Reward,
            Notebook,
            Plan,
            Workspace,
            Attempt,
            Contest,
            PersonalProblem,
            Illustration,
            Regression,
            Thread,
        ):
            model.objects.filter(user=self.user).delete()
        r = self.upload(raw)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["preview"])
        self.assertGreater(r.json()["inserted"], 10)
        self.assertFalse(Notebook.objects.filter(user=self.user).exists())
        self.assertFalse(Reward.objects.filter(user=self.user).exists())
        self.assertFalse(Snapshot.objects.filter(user=self.user).exists())
        result = self.upload(raw, r.json()["ticket"])
        self.assertEqual(result.status_code, 200, result.content)
        restored = Workspace.objects.get(user=self.user)
        self.assertEqual(restored.head, 2)
        self.assertEqual(restored.snapshots.count(), 2)
        latest = restored.snapshots.get(version=2)
        self.assertIn("common.hpp", latest.files)
        self.assertEqual(latest.cases[0]["expected"], "")
        self.assertIsNone(latest.cases[1].get("expected"))
        note = Notebook.objects.get(user=self.user, category="note")
        self.assertEqual(note.template.title, "输入模板")
        self.assertEqual(note.snapshot, latest)
        self.assertEqual(Evidence.objects.get(user=self.user).snapshot, latest)
        self.assertEqual(Reward.objects.get(user=self.user).attempt, latest.attempt)
        self.assertEqual(Profile.objects.get(user=self.user).prefs["lastTabs"], [restored.pk])
        self.assertEqual(Statement.objects.get(user=self.user).original, "授权题面原文")
        self.assertEqual(
            PersonalProblem.objects.get(user=self.user).url,
            "https://codeforces.com/problemset/problem/474/B",
        )
        self.assertEqual(self.client.get(f"/api/images/{self.image.pk}").content, self.image.data)
        self.assertEqual(ContestEvent.objects.get(user=self.user).contest.name, "周末模拟")
        self.assertEqual(Regression.objects.get(user=self.user).provenance["seed"], 101)
        self.assertEqual(Memory.objects.get(user=self.user).state, "paused")
        self.assertFalse(Turn.objects.get(thread__user=self.user).reusable)
        self.assertFalse(Usage.objects.exists())
        second = self.restore(raw)
        self.assertEqual(second["inserted"], 0, second)
        self.assertEqual(Reward.objects.filter(user=self.user).count(), 1)
        self.assertEqual(Notebook.objects.filter(user=self.other).count(), 1)

    def test_tamper_cross_account_and_missing_preview_rejected(self):
        raw = self.download()
        self.assertEqual(self.upload(raw, client=self.foreign).status_code, 403)
        self.assertEqual(self.upload(raw, client=Client()).status_code, 401)
        self.assertEqual(self.upload(raw, "invalid").status_code, 409)
        self.assertEqual(self.upload(raw.replace(b'"amount": 10', b'"amount": 90')).status_code, 403)
        self.assertEqual(self.upload(raw[:-4]).status_code, 400)
        self.assertEqual(self.upload(b"not an archive").status_code, 400)
        self.assertEqual(Reward.objects.get(user=self.user).amount, 10)
        with override_settings(SECRET_KEY="separate-production-secret-for-an-entirely-other-test-site"):
            self.client.force_login(self.user)
            self.assertEqual(self.upload(raw).status_code, 403)

    def test_rights_csrf_and_size_limits(self):
        raw = self.download()
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.user)
        self.assertEqual(self.upload(raw, client=csrf).status_code, 403)
        self.assertEqual(send(self.client, "archive/import").status_code, 415)
        with patch("core.archive.MAX_BYTES", 400):
            self.assertEqual(self.upload(raw).status_code, 413)
            self.assertEqual(send(self.client, "archive/export").status_code, 413)
        Attempt.objects.create(user=self.user, problem_id="cooling", mode="independent")
        self.assertEqual(send(self.client, "archive/export").status_code, 403)
        self.assertEqual(self.upload(raw).status_code, 403)

    def test_diverged_snapshot_is_retained_as_an_idempotent_fork(self):
        raw = self.download()
        original = dict(self.latest.files)
        self.latest.files["main.cpp"] = "int main(){return 7;}"
        self.latest.save(update_fields=["files"])
        self.note.body = "我已更正"
        self.note.save()
        preview = self.upload(raw)
        self.assertGreater(preview.json()["conflicts"], 0)
        self.assertEqual(Workspace.objects.filter(user=self.user).count(), 1)
        self.restore(raw)
        branch = Workspace.objects.get(user=self.user, slot__startswith="archive-")
        self.assertEqual(branch.snapshots.get(version=2).files, original)
        self.latest.refresh_from_db()
        self.assertEqual(self.latest.files["main.cpp"], "int main(){return 7;}")
        self.note.refresh_from_db()
        self.assertEqual(self.note.body, "我已更正")
        again = self.restore(raw)
        self.assertEqual(again["inserted"], 0)
        self.assertEqual(Workspace.objects.filter(user=self.user).count(), 2)

    def test_changed_local_data_or_preferences_reject_stale_merge(self):
        raw = self.download()
        ticket = self.upload(raw).json()["ticket"]
        self.note.body = "新的本机内容"
        self.note.save()
        stale = self.upload(raw, ticket)
        self.assertEqual(stale.status_code, 409, stale.content)
        changing = self.upload(raw).json()["ticket"]
        self.assertEqual(self.upload(raw, changing, update=True).status_code, 409)
        Profile.objects.filter(user=self.user).update(goal="green")
        self.restore(raw)
        self.assertEqual(Profile.objects.get(user=self.user).goal, "green")
        self.restore(raw, update=True)
        self.assertEqual(Profile.objects.get(user=self.user).goal, "contests")

    def test_no_credential_export_or_foreign_reference(self):
        self.note.body = "password=secret-text"
        self.note.save()
        blocked = send(self.client, "archive/export")
        self.assertEqual(blocked.status_code, 400)
        self.assertNotIn("secret-text", str(blocked.content))
        self.note.body = "恢复安全文本"
        self.note.template = Notebook.objects.get(user=self.other)
        self.note.save()
        self.assertEqual(send(self.client, "archive/export").status_code, 400)

    @override_settings(DATA_UPLOAD_MAX_MEMORY_SIZE=800)
    def test_signed_upload_stream_does_not_use_request_body_parser(self):
        raw = self.download()
        self.assertGreater(len(raw), 800)
        r = self.upload(raw)
        self.assertEqual(r.status_code, 200, r.content)

    def test_existing_invalidated_reward_never_reactivated_by_old_backup(self):
        payload = self.download()
        Reward.objects.filter(user=self.user).update(valid=False)
        self.restore(payload)
        self.assertFalse(Reward.objects.get(user=self.user).valid)

    def test_archived_ac_cannot_revive_a_withdrawn_verdict(self):
        event = ContestEvent.objects.get(user=self.user, kind="verdict")
        # Queue actions can share a timestamp. They are not additional verdicts.
        ContestEvent.objects.create(
            user=self.user,
            contest=event.contest,
            problem_id=event.problem_id,
            kind="read",
            detail="再次读题",
            minute=event.minute,
            created_at=event.created_at,
        )
        raw = self.download()
        path = f"contests/{event.contest_id}"
        current = send(self.client, path, action="voidVerdict", event=event.pk).json()
        self.assertEqual(current["score"]["solved"], 0)
        preview = self.upload(raw).json()
        self.assertEqual(preview["sections"]["events"]["inserted"], 0)
        self.assertEqual(preview["sections"]["events"]["conflicts"], 1)
        self.restore(raw)
        self.restore(raw)
        after = self.client.get("/api/" + path).json()
        self.assertEqual(after["score"]["solved"], 0)
        self.assertCountEqual([e["kind"] for e in after["events"]], ["voided", "read", "correction"])

    def test_current_verdict_wins_over_archived_withdrawal_after_id_remap(self):
        event = ContestEvent.objects.get(user=self.user, kind="verdict")
        send(self.client, f"contests/{event.contest_id}", action="voidVerdict", event=event.pk)
        raw = self.download()
        Contest.objects.filter(user=self.user).delete()
        self.restore(raw)
        restored = ContestEvent.objects.get(user=self.user, kind="voided")
        self.assertNotEqual(restored.pk, event.pk)
        self.assertNotEqual(restored.contest_id, event.contest_id)
        path = f"contests/{restored.contest_id}"
        send(self.client, path, action="restoreVerdict", event=restored.pk)
        self.restore(raw)
        active = self.client.get("/api/" + path).json()
        self.assertEqual(active["score"]["solved"], 1)
        self.assertEqual(sum(e["kind"] in ("verdict", "voided") for e in active["events"]), 1)

    def test_same_time_distinct_verdicts_are_never_collapsed_or_counted_twice(self):
        first = ContestEvent.objects.get(user=self.user, kind="verdict")
        ContestEvent.objects.create(
            user=self.user,
            contest=first.contest,
            problem_id=first.problem_id,
            kind="verdict",
            detail="WA",
            minute=first.minute - 1,
            created_at=first.created_at,
        )
        raw = self.download()
        Contest.objects.filter(user=self.user).delete()
        self.restore(raw)
        self.restore(raw)
        contest = Contest.objects.get(user=self.user)
        state = self.client.get(f"/api/contests/{contest.pk}").json()
        self.assertEqual(state["score"]["penalty"], 43)
        self.assertEqual(len(state["events"]), 2)

    def test_type_change_keeps_current_note_and_distinct_same_time_sibling(self):
        another = Notebook.objects.create(
            user=self.user,
            category="note",
            title="同一时刻另一条",
            body="另一段原文",
            created_at=self.note.created_at,
        )
        raw = self.download()
        saved = send(
            self.client,
            "notebook",
            id=self.note.id,
            version=self.note.version,
            category="scratch",
            title="本人的新类型",
            body="更正的内容",
        )
        self.assertEqual(saved.status_code, 200, saved.content)
        after = self.restore(raw)
        self.assertEqual(after["sections"]["notebook"]["conflicts"], 1)
        self.assertEqual(after["sections"]["notebook"]["inserted"], 0)
        self.assertEqual(Notebook.objects.filter(user=self.user).count(), 3)
        self.note.refresh_from_db()
        another.refresh_from_db()
        self.assertEqual((self.note.category, self.note.body), ("scratch", "更正的内容"))
        self.assertEqual(another.body, "另一段原文")

    def test_changing_a_note_category_does_not_resurrect_the_old_text(self):
        raw = self.download()
        changed = send(
            self.client,
            "notebook",
            id=self.note.pk,
            version=self.note.version,
            category="review",
            title="已更正",
            body="不要再用旧边界。",
        )
        self.assertEqual(changed.status_code, 200)
        self.restore(raw)
        self.restore(raw)
        notes = Notebook.objects.filter(user=self.user)
        self.assertEqual(notes.count(), 2)
        self.assertEqual(notes.get(pk=self.note.pk).category, "review")
        self.assertFalse(notes.filter(body="首个端点").exists())

    def test_note_identity_changes_between_preview_and_merge_are_not_lost(self):
        raw = self.download()
        ticket = self.upload(raw).json()["ticket"]
        send(
            self.client,
            "notebook",
            id=self.note.pk,
            version=self.note.version,
            category="scratch",
            title="调整分类",
            body="保留我的新稿",
        )
        result = self.upload(raw, ticket)
        self.assertEqual(result.status_code, 409)
        self.assertEqual(Notebook.objects.get(user=self.user, pk=self.note.pk).body, "保留我的新稿")

    def test_reclassified_template_does_not_revive_old_content_or_drop_dependent_note(self):
        raw = self.download()
        template = self.note.template
        self.note.delete()
        send(
            self.client,
            "notebook",
            id=template.pk,
            version=template.version,
            category="review",
            title="复盘",
            body="后来改成的复盘",
        )
        after = self.restore(raw)
        self.assertFalse(Notebook.objects.filter(user=self.user, category="template").exists())
        note = Notebook.objects.get(user=self.user, category="note")
        self.assertIsNone(note.template_id)
        self.assertEqual(note.body, "首个端点")
        self.assertTrue(any("模板" in item for item in after["messages"]))
        self.assertEqual(self.restore(raw)["inserted"], 0)

    def test_plan_intent_is_preserved_and_archives_before_it_remain_readable(self):
        Plan.objects.filter(user=self.user).update(intent="review")
        current = self.download()
        legacy = _portable(self.user, False, False)
        legacy["plans"][0].pop("intent")
        response = _make_download(self.user, legacy)
        # Only close the generated file. No HTTP request lifecycle was started here.
        with response.file_to_stream:
            old = b"".join(response.streaming_content)
        Plan.objects.filter(user=self.user).delete()
        self.restore(current)
        self.assertEqual(Plan.objects.get(user=self.user).intent, "review")
        self.restore(old)
        self.assertEqual(Plan.objects.get(user=self.user).intent, "review")
        Plan.objects.filter(user=self.user).delete()
        self.restore(old)
        self.assertEqual(Plan.objects.get(user=self.user).intent, "")

    def test_reexport_with_new_numeric_ids_does_not_duplicate_a_fork(self):
        original = self.download()
        Workspace.objects.filter(user=self.user).delete()
        self.restore(original)
        second = self.download()
        current = Snapshot.objects.get(user=self.user, version=2)
        self.assertNotEqual(current.pk, self.latest.pk)
        current.files["main.cpp"] = "int main(){return 7;}"
        current.save(update_fields=["files"])
        self.restore(original)
        self.restore(second)
        self.assertEqual(Workspace.objects.filter(user=self.user).count(), 2)
        self.assertEqual(Snapshot.objects.filter(user=self.user).count(), 4)
        self.assertEqual(Reward.objects.filter(user=self.user).count(), 1)

    def test_older_prefix_never_changes_newer_head(self):
        raw = self.download()
        new = Snapshot.objects.create(
            user=self.user,
            version=3,
            language="cpp17",
            workspace=self.ws,
            **validate_project(initial("cpp17", "int main() { return 3; }")),
        )
        Workspace.objects.filter(pk=self.ws.pk).update(head=3)
        self.restore(raw)
        self.ws.refresh_from_db()
        self.assertEqual(self.ws.head, 3)
        self.assertEqual(self.ws.snapshots.get(version=3).files, new.files)
        self.assertEqual(Workspace.objects.filter(user=self.user).count(), 1)

    def test_opening_link_before_restore_does_not_hide_its_statement(self):
        raw = self.download()
        PersonalProblem.objects.filter(user=self.user).delete()
        placeholder = PersonalProblem.objects.create(
            user=self.user,
            problem_id="474/B",
            platform="cf",
            title="后来手填的标题",
            url="https://codeforces.com/problemset/problem/474/B",
        )
        preview = self.upload(raw)
        self.assertEqual(preview.json()["sections"]["statements"]["inserted"], 1)
        placeholder.refresh_from_db()
        self.assertEqual(placeholder.revision, 0)
        self.restore(raw)
        placeholder.refresh_from_db()
        self.assertEqual(placeholder.revision, 1)
        self.assertEqual(placeholder.title, "后来手填的标题")
        self.assertEqual(placeholder.statements.get().original, "授权题面原文")

    def test_diverged_statement_never_silently_changes_current_title_or_version(self):
        source = PersonalProblem.objects.get(user=self.user)
        source.revision = 2
        source.save()
        newer = Statement.objects.create(
            user=self.user,
            problem=source,
            version=2,
            original="我完整的第二版",
            content=check_content({"statement": "第二版"}),
        )
        raw = self.download()
        newer.delete()
        source.revision = 1
        source.save()
        source.statements.filter(version=1).update(original="独立的站内版本")
        result = self.restore(raw)
        source.refresh_from_db()
        self.assertEqual(source.revision, 1)
        self.assertGreaterEqual(result["sections"]["statements"]["conflicts"], 1)
        self.assertEqual(source.statements.get().original, "独立的站内版本")

    def test_stale_disclosure_expires_even_when_file_has_not_changed(self):
        raw = self.download()
        ticket = self.upload(raw).json()["ticket"]
        later = time.time() + 16 * 60
        with patch("django.core.signing.time.time", return_value=later):
            self.assertEqual(self.upload(raw, ticket).status_code, 409)

    def test_late_archive_conflict_rolls_back_other_categories(self):
        raw = self.download()
        self.note.delete()
        ticket = self.upload(raw).json()["ticket"]
        Plan.objects.filter(user=self.user).update(pinned=False)
        result = self.upload(raw, ticket)
        self.assertEqual(result.status_code, 409)
        self.assertFalse(Notebook.objects.filter(user=self.user, category="note").exists())
        self.assertFalse(Plan.objects.get(user=self.user).pinned)

    def test_full_file_larger_than_normal_request_limit(self):
        # A realistic file with many CJK notes, not a mocked upload.
        content = "文" * 190000
        Notebook.objects.bulk_create(
            [
                Notebook(user=self.user, title="导出压力样本 " + str(i), category="note", body=content)
                for i in range(45)
            ]
        )
        raw = self.download()
        self.assertGreater(len(raw), 24 * 1024 * 1024)
        reply = self.upload(raw)
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertEqual(reply.json()["sections"]["notebook"]["kept"], 47)


class ConcurrentImports(TransactionTestCase):
    def test_two_concurrent_merges_never_repay_same_business_event(self):
        owner = User.objects.create_user("restoring")
        devices = [Client(), Client()]
        for browser in devices:
            browser.force_login(owner)
        Reward.objects.create(user=owner, rule="lesson", amount=5, event="lesson:prefix", ref="prefix")
        Evidence.objects.create(user=owner, kind="lesson", key="lesson:prefix", ref="prefix")
        payload = b"".join(send(devices[0], "archive/export").streaming_content)
        Reward.objects.filter(user=owner).delete()
        Evidence.objects.filter(user=owner).delete()
        preview = devices[0].post(
            "/api/archive/import", data=payload, content_type="application/octet-stream"
        )
        proof = preview.json()["ticket"]

        def restore(index):
            return (
                devices[index]
                .post(
                    "/api/archive/import?action=merge",
                    data=payload,
                    content_type="application/octet-stream",
                    HTTP_X_CODEBENCH_PREVIEW=proof,
                )
                .status_code
            )

        self.assertEqual(sorted(race(restore)), [200, 409])
        self.assertEqual(Reward.objects.filter(user=owner).count(), 1)
        self.assertEqual(Evidence.objects.filter(user=owner).count(), 1)
