"""Read-only, versioned CodeBench materials. Never serialize solutions to a challenge client."""

from .arithmetic import arithmetic
from .basics import basics
from .binary import binary, monotonicity
from .combinatorics import combinations, strings
from .containers import queue, stack
from .contest import coordination, model, rules
from .cpp import implementation
from .dynamic import dp, knapsack, unbounded
from .experiments import cooling_lab, duel, tests_lesson
from .external import EXTERNAL
from .finish import checklist, review, triage
from .graph import bfs, dfs, graph
from .linear import counting, difference, enumeration, simulation
from .modeling import complexity, modeling
from .networks import dsu, shortest, tree
from .optimization import binary_answer
from .ordering import greedy, sorting
from .prefix import prefix as _prefix
from .reasoning import counterexample, debugging, invariants
from .scanning import bits, compression, pointers, window
from .schema import index, with_transfers
from .search import backtracking, recursion
from .transfer_basic import EXTRA_BASIC
from .transfer_cpp import EXTRA_CPP
from .transfer_graph import EXTRA_GRAPH
from .transfer_math import EXTRA_MATH
from .validation import check

_COURSES = [
    modeling,
    complexity,
    *basics,
    *implementation,
    simulation,
    enumeration,
    sorting,
    _prefix,
    difference,
    counting,
    binary,
    monotonicity,
    greedy,
    binary_answer,
    pointers,
    window,
    compression,
    bits,
    *arithmetic,
    combinations,
    strings,
    stack,
    queue,
    recursion,
    backtracking,
    graph,
    dfs,
    bfs,
    dsu,
    tree,
    shortest,
    dp,
    knapsack,
    unbounded,
    invariants,
    counterexample,
    debugging,
    rules,
    coordination,
    model,
    cooling_lab,
    tests_lesson,
    duel,
    triage,
    checklist,
    review,
]
_UNITS = with_transfers(_COURSES, EXTRA_CPP, EXTRA_BASIC, EXTRA_MATH, EXTRA_GRAPH)
LESSONS = index(lesson for lesson, problems in _UNITS)
PROBLEMS = index(problem for lesson, problems in _UNITS for problem in problems)

# A source that explicitly works through another exercise can no longer be
# treated as unrelated evidence of a first encounter with that exercise.
LESSON_EXPOSURES = {
    "icpc-3": ["all-journeys"],
    "icpc-4": ["cooling"],
    "icpc-6": ["cooling"],
    "icpc-9": ["cooling"],
}
PROBLEM_EXPOSURES = {"lab-segments": ["segments"], "shrink-index": ["cooling"]}


def validate(lessons=LESSONS, problems=PROBLEMS, external=EXTERNAL) -> list[str]:
    return check(lessons, problems, external)


__all__ = ["LESSONS", "PROBLEMS", "EXTERNAL", "LESSON_EXPOSURES", "PROBLEM_EXPOSURES", "validate"]
