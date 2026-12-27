"""Server-independent checks for the shipped material, never a test of a student's code."""

import json
import unittest
from copy import deepcopy
from itertools import product

from curriculum import EXTERNAL, LESSONS, PROBLEMS, validate


class CatalogTest(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(validate(), [])
        for collection in (LESSONS, PROBLEMS, EXTERNAL):
            self.assertEqual(collection, json.loads(json.dumps(collection)))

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
