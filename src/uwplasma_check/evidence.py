"""Validate submitted measurements and independent review records offline.

Simulation evidence comes from an end-to-end JAX run through the supported
entry point, device, solver or time stepper, and output diagnostics. Record
the input, environment, precision, execution command, and observables with
errors or tolerances. Record cold and warm measurements when timing a run.

Gradient evidence runs jax.grad from representative inputs through the full
workflow to a scalar objective and compares it with an independent analytic
or numerical reference. Record JVP and VJP checks for the implemented paths.
Literature evidence identifies the relevant equations, cases, tables, or
figures from papers or books and states which model, method, or result each
source supports.
"""

import json
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree

SCIENTIFIC = {"physics", "numerics", "mathematics", "algorithm", "solvax", "jvp",
              "vjp", "grad", "simulation", "literature", "device", "performance", "repository-size"}
SCIENTIFIC_PATH_TOPICS = {"physics", "numerics", "mathematics", "algorithm", "jvp", "vjp", "grad", "simulation"}
EXECUTABLE_TOPICS = {"grad", "simulation"}
EXECUTABLE_SUFFIXES = {".py", ".sh", ".bash", ".jl", ".m", ".r", ".c", ".cc", ".cpp",
                       ".cu", ".f", ".f90", ".f95", ".rs"}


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


def identity(value):
    return value.strip().casefold() if isinstance(value, str) else ""


def review_result(path: Path, head: str, tracked: set[str], changed=None):
    record = json.loads(path.read_text(encoding="utf-8"))
    if record["revision"] != head:
        yield "E002", 1, "Review revision differs from the scanned commit"
    author = identity(record.get("author"))
    verifier = identity(record.get("verifier"))
    if not author or not verifier or author == verifier:
        yield "E003", 1, "Provide distinct, nonblank author and verifier identifiers"
    passing = 0
    for topic in sorted(SCIENTIFIC):
        item = record["evidence"].get(topic, {})
        if item.get("status") == "inapplicable" and substantive(item.get("reason")):
            continue
        evidence_path = item.get("path")
        if (item.get("status") != "pass" or evidence_path not in tracked
                or not substantive(item.get("reference")) or not substantive(item.get("result"))
                or (topic in SCIENTIFIC_PATH_TOPICS and not scientific_path(evidence_path))
                or (topic in EXECUTABLE_TOPICS
                    and PurePosixPath(evidence_path).suffix.lower() not in EXECUTABLE_SUFFIXES)):
            yield "E004", 1, f"Missing result, tracked evidence or reference for {topic}"
        else:
            passing += 1
    if not passing and any(
        PurePosixPath(name).suffix.lower() not in {".md", ".markdown", ".rst", ".txt"}
        for name in (tracked if changed is None else changed)
    ):
        yield "E005", 1, "Provide an applicable result for a change beyond documentation"
