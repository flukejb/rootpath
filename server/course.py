"""Loads and validates the course from content/*.toml."""
import re
import tomllib

from .config import CONTENT_DIR

SLUG = re.compile(r"^[a-z0-9-]+$")
EXERCISE_KEYS = {
    "id", "title", "prompt", "hints", "setup", "ran", "any_exit", "check",
    "answer", "accept", "solution", "explain",
}


class CourseError(Exception):
    pass


def load(directory=CONTENT_DIR):
    levels, seen = [], set()
    for path in sorted(directory.glob("*.toml")):
        with open(path, "rb") as fh:
            level = tomllib.load(fh)
        for lesson in level["lessons"]:
            for ex in lesson["exercises"]:
                where = f"{path.name}: {ex.get('id')}"
                if unknown := set(ex) - EXERCISE_KEYS:
                    raise CourseError(f"{where}: unknown keys {sorted(unknown)}")
                if not SLUG.match(ex.get("id", "")) or ex["id"] in seen:
                    raise CourseError(f"{where}: id missing, malformed or reused")
                if not {"ran", "check", "answer", "accept"} & set(ex):
                    raise CourseError(f"{where}: nothing to check")
                for key in ("title", "prompt", "solution", "explain"):
                    if not ex.get(key):
                        raise CourseError(f"{where}: missing {key}")
                if "ran" in ex:
                    re.compile(ex["ran"])
                seen.add(ex["id"])
        levels.append(level)
    if not levels:
        raise CourseError(f"no course files in {directory}")
    return levels


def index(levels):
    return {ex["id"]: ex for lv in levels for ls in lv["lessons"] for ex in ls["exercises"]}


def wants_answer(ex):
    return "answer" in ex or "accept" in ex


def public(levels):
    """The course as the browser sees it: no solutions or check scripts."""
    return [
        {
            "id": lv["id"], "title": lv["title"], "summary": lv["summary"],
            "lessons": [
                {
                    "id": ls["id"], "title": ls["title"], "intro": ls["intro"].strip(),
                    "exercises": [
                        {
                            "id": ex["id"], "title": ex["title"], "prompt": ex["prompt"].strip(),
                            "hints": ex.get("hints", []), "answer": wants_answer(ex),
                        }
                        for ex in ls["exercises"]
                    ],
                }
                for ls in lv["lessons"]
            ],
        }
        for lv in levels
    ]
