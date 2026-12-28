"""Prepares exercises and decides whether they are done."""
import re

from .course import wants_answer
from .lab import LabError

MARK = "\n--lab-section--\n"


async def prepare(lab, ex):
    """Put the machine in the exercise's starting state and forget old commands.

    Returns what setup wrote to stderr, which the tests treat as a mistake.
    """
    code, out, err = await lab.script(ex.get("setup", "") + "\n: > /var/lib/lab/history\n", timeout=60)
    if code:
        raise LabError(f"Could not set up this exercise: {(err or out).strip()[-300:]}")
    return err


def matched(ex, history):
    pattern = re.compile(ex["ran"])
    for record in history.splitlines():
        parts = record.split("\t", 3)
        if len(parts) == 4 and (parts[0] == "0" or ex.get("any_exit")) and pattern.search(parts[3].strip()):
            return True
    return False


def normal(text):
    return " ".join(text.split()).casefold()


async def check(lab, ex, answer=None):
    """Return (passed, message)."""
    if wants_answer(ex) and not (answer or "").strip():
        return False, "Type your answer in the box first."
    body = (
        "cat /var/lib/lab/history\n"
        f"printf '{MARK.encode('unicode_escape').decode()}'\n"
        f"( {ex.get('answer', ':')}\n) 2>/dev/null\n"
        f"printf '{MARK.encode('unicode_escape').decode()}'\n"
        f"( {ex.get('check', ':')}\n) 2>/dev/null\n"
    )
    code, out, err = await lab.script(body)
    parts = out.split(MARK)
    if len(parts) != 3:
        raise LabError(f"The check did not run: {(err or out).strip()[-300:]}")
    history, expected, message = parts
    if wants_answer(ex):
        good = [normal(a) for a in ex.get("accept", []) + expected.splitlines() if a.strip()]
        if normal(answer) not in good:
            return False, "That's not the answer the machine gives. Look again and retry."
    if "ran" in ex and not matched(ex, history):
        return False, message.strip() or "The command this exercise asks for hasn't been run successfully yet."
    if code:
        return False, message.strip() or "The machine isn't in the state this exercise asks for yet."
    return True, ""
