"""Server-independent checks for the shipped material, never a test of a student's code."""

import json
import unittest
from copy import deepcopy
from itertools import product

from curriculum import EXTERNAL, LESSON_EXPOSURES, LESSONS, PROBLEM_EXPOSURES, PROBLEMS, validate
from curriculum.oracle_cases import fixtures
from curriculum.practice_goals import PRACTICE_GOALS
from curriculum.small_cases import small_fixtures


class CatalogTest(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(validate(), [])
        for collection in (LESSONS, PROBLEMS, EXTERNAL):
            self.assertEqual(collection, json.loads(json.dumps(collection)))

    def test_lessons_offer_distinct_questions_for_choosing_and_recalling(self):
        for field in ("intro", "recall"):
            prompts = [lesson.get(field, "") for lesson in LESSONS.values()]
            self.assertEqual(len(set(prompts)), len(LESSONS))
            self.assertTrue(all(10 <= len(p) <= 80 and p.endswith("？") for p in prompts))
            broken = deepcopy(LESSONS)
            broken["prefix"][field] = ""
            self.assertTrue(any("prefix" in e and field in e for e in validate(lessons=broken)))
        for key, lesson in LESSONS.items():
            with self.subTest(lesson=key):
                self.assertGreaterEqual(lesson["version"], 2)
                self.assertNotEqual(lesson["intro"], lesson["recall"])
                self.assertNotIn(lesson["quiz"]["options"][lesson["quiz"]["answer"]], lesson["intro"])

    def test_prefix_walkthrough(self):
        lesson = LESSONS["prefix"]
        self.assertIn("[2, 4]", lesson["prediction"])
        self.assertIn("10 - 3 = 7", lesson["predictionAnswer"])
        self.assertEqual(lesson["guided"], "library")
        self.assertIn("cooling", lesson["variants"])
        self.assertIn("segments", lesson["variants"])
        library = PROBLEMS["library"]["samples"]
        self.assertEqual(library[0]["input"], "4 3\n3 -2 5 4\n2 4\n1 1\n2 2\n")
        self.assertEqual(library[0]["expected"], "7\n3\n-2\n")
        self.assertEqual(library[1]["expected"], "3000000000\n")
        self.assertEqual(PROBLEMS["cooling"]["samples"][0]["expected"], "2\n1\n0\n0\n")
        self.assertTrue(PROBLEMS["segments"]["independent"])

    def test_cooling_oracle(self):
        queries = broken = corrected = 0
        for n in range(1, 7):
            for t in product((-1, 0, 1), repeat=n):
                s = [0, 0]
                for i in range(1, n):
                    s.append(s[-1] + (t[i] < t[i - 1]))
                for left in range(1, n + 1):
                    for right in range(left, n + 1):
                        queries += 1
                        slow = sum(t[i] < t[i - 1] for i in range(left, right))
                        broken += s[right] - s[left - 1] != slow
                        corrected += s[right] - s[left] != slow
        self.assertEqual((queries, broken, corrected), (19956, 4647, 0))

    def test_binary_routes(self):
        self.assertNotEqual(LESSONS["binary"]["guided"], LESSONS["monotonicity"]["guided"])
        self.assertIn("monotonicity", LESSONS["binary-answer"]["prerequisites"])
        self.assertIn("last-le", LESSONS["binary"]["variants"])
        self.assertIn("二分死循环", LESSONS["binary"]["keywords"])

    def test_cycle_is_reported(self):
        lessons = deepcopy(LESSONS)
        lessons["prefix"]["prerequisites"].append("prefix")
        self.assertTrue(any("环" in error for error in validate(lessons)))

    def test_broken_link_is_reported(self):
        lessons = deepcopy(LESSONS)
        lessons["prefix"]["prerequisites"].append("unwritten")
        self.assertTrue(any("unwritten" in error for error in validate(lessons)))

    def test_no_fake_independent_variant(self):
        lessons = deepcopy(LESSONS)
        lessons["prefix"]["variants"] = ["library"]
        self.assertTrue(any("变式" in error for error in validate(lessons)))

    def test_missing_solution_is_reported(self):
        problems = deepcopy(PROBLEMS)
        problems["cooling"]["solution"] = []
        self.assertTrue(any("cooling" in error for error in validate(problems=problems)))

    def test_topic_has_two_distinct_transfer_tasks(self):
        for key, lesson in LESSONS.items():
            with self.subTest(skill=key):
                variants = [PROBLEMS[ref] for ref in lesson["variants"]]
                self.assertGreaterEqual(len({p["statement"] for p in variants}), 2)
                self.assertTrue(all(p["independent"] for p in variants))
                self.assertTrue(all(key in p["skills"] for p in variants))

    def test_exercise_specific_teaching_goals(self):
        self.assertEqual(set(PRACTICE_GOALS), set(PROBLEMS))
        self.assertEqual(len(PRACTICE_GOALS), len(set(PRACTICE_GOALS.values())))
        for key, item in PROBLEMS.items():
            self.assertEqual(item["scope"], PRACTICE_GOALS[key])
            self.assertNotEqual(item["scope"], LESSONS[item["lesson"]]["scope"])

    def test_all_programs_have_independent_offline_cases(self):
        small = small_fixtures()
        programs = {k for k, p in PROBLEMS.items() if p["kind"] == "code"}
        self.assertLessEqual(set(small), programs)
        for key in programs:
            with self.subTest(exercise=key):
                cases = [*small.get(key, ()), *fixtures(key)]
                self.assertTrue(cases)
                self.assertTrue(all(c["input"] and c["expected"] for c in cases))
                originals = PROBLEMS[key]["samples"] + PROBLEMS[key]["tests"]
                self.assertTrue({c["input"] for c in cases} - {c["input"] for c in originals})

    def test_complete_required_coverage_is_independent_of_current_index(self):
        lessons = deepcopy(LESSONS)
        del lessons["icpc-8"]
        issues = validate(lessons=lessons, external=EXTERNAL[1:])
        self.assertTrue(any("缺少必修课 icpc-8" in e for e in issues))
        self.assertTrue(any("缺少指定的原题入口 339/A" in e for e in issues))

    def test_bad_external_paths_are_rejected(self):
        for url in (
            "https://www.luogu.com.cn/problem/CF474B",
            "https://codeforces.com/problemset/problem/474/B?src=code",
            "https://codeforces.com.example.org/problemset/problem/474/B",
        ):
            items = deepcopy(EXTERNAL)
            next(row for row in items if row["id"] == "474/B")["url"] = url
            self.assertTrue(any("474/B" in e for e in validate(external=items)))
        lessons = deepcopy(LESSONS)
        lessons["prefix"]["reading"][0]["url"] = "https://oi.wiki/basic/mispelled/"
        self.assertTrue(any("prefix" in e for e in validate(lessons)))

    def test_extension_skills(self):
        by_id = {row["id"]: set(row["skills"]) for row in EXTERNAL}
        self.assertEqual(by_id["474/B"], {"prefix", "binary"})
        for key in ("P1182", "P2678"):
            self.assertTrue({"greedy", "binary-answer"} <= by_id[key])
        self.assertTrue({"sorting", "dsu"} <= by_id["P1111"])
        self.assertIn("prime", by_id["P1036"])

    def test_sources_of_prior_exposure_are_traceable(self):
        self.assertIn("cooling", LESSON_EXPOSURES["icpc-4"])
        self.assertIn("segments", PROBLEM_EXPOSURES["lab-segments"])
        for mapping, index in ((LESSON_EXPOSURES, LESSONS), (PROBLEM_EXPOSURES, PROBLEMS)):
            for source, targets in mapping.items():
                self.assertIn(source, index)
                self.assertTrue(targets)
                for ref in targets:
                    self.assertTrue(PROBLEMS[ref]["independent"])

    def test_icpc_penalty_and_time_windows(self):
        self.assertIn("92 分钟", LESSONS["icpc-1"]["predictionAnswer"])
        for key, answer in (("penalty-92", "92"), ("penalty-112", "112")):
            item = PROBLEMS[key]["quiz"]
            self.assertIn(answer, item["options"][item["answer"]])
        steps = " ".join(LESSONS["icpc-9"]["steps"])
        for minutes in (10, 15, 30, 45, 90):
            self.assertIn(f"{minutes} 分钟", steps)

    def test_specific_search_terms(self):
        for skill, text in (
            ("binary", "二分死循环"),
            ("initialization", "多组数据第二组错"),
            ("integers", "long long 还是溢出"),
        ):
            self.assertIn(text, LESSONS[skill]["keywords"])

    def test_packed_cooling_queries_follow_original_oracle(self):
        packed = next(fixtures("cooling"))
        header, temperatures, *queries = packed["input"].splitlines()
        n, q = map(int, header.split())
        temp = list(map(int, temperatures.split()))
        self.assertEqual((len(temp), len(queries)), (n, q))
        self.assertEqual(q, 19956)
        sums = [0, 0]
        for i in range(1, n):
            sums.append(sums[-1] + (temp[i] < temp[i - 1]))
        mismatches = 0
        for query, expected in zip(queries, packed["expected"].splitlines(), strict=True):
            left, right = map(int, query.split())
            self.assertTrue(1 <= left <= right <= n)
            self.assertEqual(sums[right] - sums[left], int(expected))
            mismatches += sums[right] - sums[left - 1] != int(expected)
        self.assertEqual(mismatches, 4647)

    def test_bad_quiz_and_malformed_case_are_rejected(self):
        lessons = deepcopy(LESSONS)
        problems = deepcopy(PROBLEMS)
        lessons["binary"]["quiz"]["answer"] = -1
        problems["library"]["samples"][0] = None
        issues = validate(lessons, problems)
        self.assertTrue(any("binary 理解检查" in item for item in issues))
        self.assertTrue(any("library 的 samples" in item for item in issues))

    def test_whitespace_input_and_empty_output_are_not_missing(self):
        problems = deepcopy(PROBLEMS)
        row = problems["word-length"]["tests"][1]
        self.assertEqual(row["input"], "   \n")
        row["expected"] = ""
        self.assertEqual(validate(problems=problems), [])
        del row["expected"]
        self.assertTrue(any("word-length" in error for error in validate(problems=problems)))

    def test_template_arguments_are_preserved_in_safe_markdown(self):
        lessons = deepcopy(LESSONS)
        lessons["indices"]["steps"].append("使用 vector<int>，然后输出 a*b*c。")
        self.assertTrue(any("Markdown" in error for error in validate(lessons)))
        lessons["indices"]["steps"][-1] = "使用 `vector<int>`，然后输出 `a*b*c`。"
        self.assertEqual(validate(lessons), [])

    def test_invalid_disciplines_return_actionable_issues(self):
        lessons = deepcopy(LESSONS)
        problems = deepcopy(PROBLEMS)
        lessons["binary"]["reading"] = 1
        lessons["integers"]["guided"] = ["poster-area"]
        problems["library"]["skills"] = 5
        problems["segments"]["lesson"] = []
        messages = validate(lessons, problems)
        for ref in ("binary", "integers", "library", "segments"):
            self.assertTrue(any(ref in message for message in messages))

    def test_skill_coverage_inventory(self):
        from curriculum.report import inventory, markdown_table

        report = inventory()
        self.assertEqual(report["counts"]["lessons"], len(LESSONS))
        self.assertEqual(report["counts"]["exercises"], len(PROBLEMS))
        table = markdown_table(report)
        for row in report["rows"]:
            self.assertIn(row["title"], table)
            self.assertIn(row["guided"], table)
            for variant in row["variants"]:
                self.assertIn(variant, table)
