"""Validate submitted measurements and independent review records offline."""

import json
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree

PRIMARY = {"opus-5-5", "sol-6-2", "neon"}
REVIEW = {"fable-5-2": "low", "astra-6-2": "low", "carbon": "low",
          "sonnet-5-5": "medium", "sol-6-2": "medium"}
FAMILY = {"sonnet-5-5": "claude", "opus-5-5": "claude", "fable-5-2": "claude",
          "astra-6-2": "codex", "sol-6-2": "codex",
          "carbon": "antigravity", "neon": "antigravity"}
SCIENTIFIC = {"physics", "numerics", "mathematics", "algorithm", "solvax", "jvp",
              "vjp", "device", "performance", "repository-size"}


def coverage_result(path: Path):
    root = ElementTree.parse(path).getroot()
    covered = int(root.attrib["lines-covered"])
    total = int(root.attrib["lines-valid"])
    if not 0 <= covered <= total or total == 0:
        raise ValueError("invalid coverage line counts")
    if covered * 100 < total * 95:
        yield "E001", 1, f"Coverage {covered}/{total} is below 95%"


def scientific_path(name):
    parts = PurePosixPath(name).parts
    return any(p in {"test", "tests", "benchmark", "benchmarks", "validation", "verification"} or
               p.startswith(("test_", "benchmark_")) for p in parts)


def substantive(value):
    return isinstance(value, str) and len(value.strip()) >= 10


def review_result(path: Path, head: str, tracked: set[str], changed=None):
    record = json.loads(path.read_text(encoding="utf-8"))
    if record["revision"] != head:
        yield "E002", 1, "Review revision differs from the scanned commit"
    for role, profiles in (("primary", dict.fromkeys(PRIMARY, "medium")), ("reviewer", REVIEW)):
        entry = record[role]
        if entry["model"] not in profiles or entry["effort"] != profiles[entry["model"]]:
            yield "E003", 1, f"Invalid {role} model or reasoning effort"
    if FAMILY.get(record["primary"]["model"]) == FAMILY.get(record["reviewer"]["model"]):
        yield "E003", 1, "Use an independent reviewer from a different model family"
    passing = 0
    for topic in sorted(SCIENTIFIC):
        item = record["evidence"].get(topic, {})
        if item.get("status") == "inapplicable" and substantive(item.get("reason")):
            continue
        if (item.get("status") != "pass" or item.get("path") not in tracked
                or not substantive(item.get("reference")) or not substantive(item.get("result"))
                or (topic in {"physics", "numerics", "mathematics", "algorithm", "jvp", "vjp"}
                    and not scientific_path(item["path"]))):
            yield "E004", 1, f"Missing result, tracked evidence or reference for {topic}"
        else:
            passing += 1
    if not passing and any(
        PurePosixPath(name).suffix.lower() not in {".md", ".markdown", ".rst", ".txt"}
        for name in (tracked if changed is None else changed)
    ):
        yield "E005", 1, "Provide an applicable result for a change beyond documentation"
