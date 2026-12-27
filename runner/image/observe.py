"""Runs only inside the Python task container, with the same isolation as the pupil."""

import json
import os
import runpy
import sys


def observe():
    if (
        os.name != "posix"
        or os.getpid() == 1
        or os.getppid() != 1
        or os.geteuid() != 65534
        or os.getcwd() != "/work"
        or __file__ != "/usr/local/lib/cbobserve.py"
        or not sys.flags.isolated
    ):
        raise SystemExit("Requires the isolated CodeBench task image")
    target = os.path.abspath(sys.argv[1])
    with open("cb-break.dat", encoding="utf-8") as stream:
        points = [
            (name.rstrip("\n"), int(line)) for raw in stream for line, name in [raw.split("\t", 1)]
        ]
    allowed = {"/work/" + name: name for name, line in points if line == 0}
    stops = {point for point in points if point[1] != 0}
    step = not stops
    count = 0

    def position(frame):
        return {
            "file": allowed[frame.f_code.co_filename],
            "line": frame.f_lineno,
            "function": frame.f_code.co_name[:90],
        }

    def trace(frame, event, _):
        nonlocal step, count
        if count >= 30 or frame.f_code.co_filename not in allowed:
            return None
        if event != "line" or not (
            step or (allowed[frame.f_code.co_filename], frame.f_lineno) in stops
        ):
            return trace
        current = frame
        stack = []
        while current is not None and len(stack) < 7:
            if current.f_code.co_filename in allowed:
                stack.append(position(current))
            current = current.f_back
        values = {}
        for name, value in frame.f_locals.items():
            if len(values) >= 12:
                break
            if name.startswith("__") or type(value) not in (str, int, bool, float, type(None)):
                continue
            if type(value) is str:
                value = value[:60]
            if type(value) is int and value.bit_length() > 160:
                continue
            values[name[:45]] = repr(value)
        frame_data = json.dumps({"stack": stack, "values": values}, ensure_ascii=False)
        os.write(2, b"\nCBSTOP " + frame_data.encode("utf-8", "replace") + b"\n")
        command = os.read(10, 1)
        count += 1
        step = command == b"s"
        if command not in (b"s", b"c") or count == 30:
            sys.settrace(None)
            return None
        return trace

    sys.path.insert(0, os.path.dirname(target))
    sys.argv = [target]
    sys.settrace(trace)
    runpy.run_path(target, run_name="__main__")


if __name__ == "__main__":
    observe()
