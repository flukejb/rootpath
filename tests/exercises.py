"""Plays every exercise on a real practice machine, through a real terminal.

For each one: set it up, make sure it is NOT already passing, type the model
solution, make sure it passes. Usage:

    LAB_CONTAINER=lab-test python3 -m tests.exercises [ID or level id ...]
"""
import asyncio
import re
import sys
import time

from server import checker, course
from server.lab import Lab, LabError

ANSI = re.compile(r"\x1b(\][^\x07]*\x07|\[[0-9;?]*[A-Za-z])")


async def type_in(term, text):
    """Type line by line, waiting for a prompt each time, as a person would."""
    start = len(term.buffer)
    for line in text.strip().split("\n"):
        before = term.buffer.count(b"\x1b]7777;done")
        sent = len(term.buffer)
        term.write(line.encode() + b"\n")
        for _ in range(300):
            await asyncio.sleep(0.05)
            more = bytes(term.buffer[sent:]).endswith((b"\r\n> ", b"\x1b[?2004h> "))
            if more or term.buffer.count(b"\x1b]7777;done") > before:
                break
        else:
            raise LabError(f"stuck on {line!r}: {bytes(term.buffer[-300:])!r}")
    return ANSI.sub("", bytes(term.buffer[start:]).decode(errors="replace"))


async def ready(term):
    for _ in range(100):
        if b"$ " in term.buffer:
            return
        await asyncio.sleep(0.05)
    raise LabError("no prompt")


async def play(lab, ex):
    term = lab.get_terminal(200, 50)
    await ready(term)
    if noise := await checker.prepare(lab, ex):
        return f"setup complains: {noise.strip()}"
    passed, _ = await checker.check(lab, ex, "definitely wrong")
    if passed:
        return "passes before doing anything"
    screen = await type_in(term, ex["solution"])
    answer = None
    if course.wants_answer(ex):
        _, out, _ = await lab.script(ex.get("answer", ":"))
        good = ex.get("accept", []) + out.split("\n")
        answer = next((a for a in good if a.strip()), None)
        if answer is None:
            return "the answer script prints nothing"
        if not any(g.strip() and g.strip() in screen for g in good):
            return f"the solution never shows the answer {answer!r}: {screen[-200:]!r}"
    # Same shape as the page: it checks again after each command.
    for _ in range(5):
        passed, message = await checker.check(lab, ex, answer)
        if passed:
            return None
        await asyncio.sleep(0.5)
    return f"the solution fails: {message} | {screen[-500:]!r}"


async def main(wanted):
    lab = Lab()
    await lab.ensure()
    failures = count = 0
    for level in course.load():
        for lesson in level["lessons"]:
            for ex in lesson["exercises"]:
                if wanted and not wanted & {ex["id"], level["id"]}:
                    continue
                count += 1
                began = time.monotonic()
                try:
                    problem = await play(lab, ex)
                except LabError as err:
                    problem = f"error: {err}"
                if problem:
                    failures += 1
                    print(f"FAIL {level['id']}/{ex['id']}: {problem}", flush=True)
                elif "-v" in sys.argv:
                    print(f"ok   {ex['id']} {time.monotonic() - began:.1f}s", flush=True)
    print(f"{count - failures} of {count} exercises pass")
    lab.terminal and lab.terminal.close()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main({a for a in sys.argv[1:] if not a.startswith("-")})))
