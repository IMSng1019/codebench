"""Read-only, versioned CodeBench materials. Never serialize solutions to a challenge client."""

from .arithmetic import arithmetic
from .basics import basics
from .binary import binary, monotonicity
from .combinatorics import combinations, strings
from .cpp import implementation
from .external import EXTERNAL
from .linear import counting, difference, enumeration, simulation
from .modeling import complexity, modeling
from .optimization import binary_answer
from .ordering import greedy, sorting
from .prefix import prefix as _prefix
from .scanning import bits, compression, pointers, window
from .schema import index
from .validation import check

_UNITS = [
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
]
LESSONS = index(lesson for lesson, problems in _UNITS)
PROBLEMS = index(problem for lesson, problems in _UNITS for problem in problems)


def validate(lessons=LESSONS, problems=PROBLEMS, external=EXTERNAL) -> list[str]:
    return check(lessons, problems, external)


__all__ = ["LESSONS", "PROBLEMS", "EXTERNAL", "validate"]
