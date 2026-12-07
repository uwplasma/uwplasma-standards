"""Read committed Git objects without executing code from the inspected tree."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from xml.etree.ElementTree import ParseError

from .evidence import coverage_result, review_result
from .rules import SOURCE_SUFFIXES, check_file, check_prose


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], stderr=subprocess.PIPE)


def revision(repo, value):
    return git(repo, "rev-parse", "--verify", "--end-of-options", value + "^{commit}").decode().strip()


def snapshot(repo, head):
    entries = {}
    for row in git(repo, "ls-tree", "-rz", "-l", head).split(b"\0"):
        if row:
            info, name = row.split(b"\t", 1)
            mode, _, oid, size = info.split()
            if mode in (b"100644", b"100755"):
                entries[os.fsdecode(name)] = oid, int(size)
    return entries


def blobs(repo, entries, names):
    # A single Git process avoids a process launch per tracked file.
    with tempfile.TemporaryFile() as requests:
        for name in names:
            requests.write(entries[name][0] + b"\n")
        requests.seek(0)
        with subprocess.Popen(["git", "-C", repo, "cat-file", "--batch"],
                              stdin=requests, stdout=subprocess.PIPE) as proc:
            try:
                for name in names:
                    oid, size = entries[name]
                    header = proc.stdout.readline().split()
                    if header != [oid, b"blob", str(size).encode()]:
                        raise ValueError("Git object unavailable")
                    data = proc.stdout.read(size)
                    if proc.stdout.read(1) != b"\n":
                        raise ValueError("Incomplete Git blob")
                    yield name, data
            finally:
                proc.stdout.close()


DATA = {".json", ".csv", ".tsv", ".nc", ".netcdf", ".npz", ".npy", ".h5", ".hdf5"}
MEDIA = {".png", ".webp"}
TEXT = SOURCE_SUFFIXES | {".md", ".markdown", ".rst"}
REFERENCE = re.compile(rb"(?<![\w.()+-])[\w.()+-]+\.(?:json|csv|tsv|nc|netcdf|npz|npy|h5|hdf5|png|webp)\b", re.I)
PROVENANCE = re.compile(rb"source|provenance|generat|reproduc|benchmark", re.I)


def referenced_assets(name, data, assets, by_basename):
    for match in set(REFERENCE.findall(data)):
        paths = by_basename.get(os.fsdecode(match), ())
        for path in paths:
            if path == name or path not in assets:
                continue
            if len(paths) != 1 and os.fsencode(path) not in data:
                continue
            if assets[path] in DATA or (
                PurePosixPath(name).suffix.lower() in {".md", ".markdown", ".rst", ".txt"}
                and PROVENANCE.search(data)
            ):
                yield path


def scan(args):
    if args.max_blob_bytes is not None and args.max_blob_bytes <= 0:
        raise ValueError("blob limit must be positive")
    repo = args.repo
    head = revision(repo, args.head)
    entries = snapshot(repo, head)
    files = set(entries)
    selected = files
    changed = set()
    start = None
    commits = []
    if args.base:
        base = revision(repo, args.base)
        start = git(repo, "merge-base", base, head).decode().strip()
        names = git(repo, "diff", "--no-renames", "--name-only", "-z", start, head)
        changed = {os.fsdecode(name) for name in names.split(b"\0") if name}
        selected = files & changed
        commits = git(repo, "rev-list", "--reverse", start + ".." + head).decode().split()
    if args.require_evidence and not (args.coverage and args.review):
        raise ValueError("the evidence gate requires both --coverage and --review")
    for commit in commits:
        author, committer, body = git(repo, "show", "-s", "--format=%an <%ae>%x00%cn <%ce>%x00%B", commit).decode(errors="replace").split("\0", 2)
        if args.author and author.rsplit(" <", 1)[0] != args.author:
            yield commit, 1, "AUTHOR", "Commit author differs from requested identity"
        for identity in (author, committer):
            if re.search(r"\b(?:claude|codex|copilot|chatgpt|gemini)(?:\[bot\]|\b)", identity, re.I):
                yield commit, 1, "AI-IDENTITY", "Review automated attribution in commit metadata"
        for code, line, msg in check_prose(body, kind="commit"):
            yield commit, line, code, msg
    for path, rules in ((args.pr_body, lambda p: check_prose(p.read_text(), kind="pr")),
                        (args.coverage, coverage_result),
                        (args.review, lambda p: review_result(p, head, files))):
        if path:
            for code, line, msg in rules(path):
                yield path.name, line, code, msg
    assets = {}
    by_basename = {}
    for name in files:
        path = PurePosixPath(name)
        suffix = path.suffix.lower()
        if suffix in DATA | MEDIA and path.name not in {"package-lock.json", "tsconfig.json"}:
            assets[name] = suffix
            by_basename.setdefault(path.name, []).append(name)
    candidates = {name: assets[name] for name in assets.keys() & selected}
    changed_text = {name for name in changed if PurePosixPath(name).suffix.lower() in TEXT}
    # Recheck unchanged assets whose references may be removed by this diff.
    if start and assets and changed_text:
        before = snapshot(repo, start)
        for name, data in blobs(repo, before, sorted(changed_text & before.keys())):
            for asset in referenced_assets(name, data, assets, by_basename):
                candidates[asset] = assets[asset]
    to_read = []
    for name in sorted(selected):
        path = PurePosixPath(name)
        suffix = path.suffix.lower()
        if args.max_blob_bytes and entries[name][1] > args.max_blob_bytes:
            yield name, 1, "SIZE", f"Blob exceeds configured limit of {args.max_blob_bytes} bytes"
        if suffix in TEXT:
            to_read.append(name)
        else:
            for code, line, msg in check_file(name, b""):
                yield name, line, code, msg
    decks = {n for n in files if n.endswith(".toml")}
    deck_names = {PurePosixPath(n).name for n in decks}
    # Context outside the diff can supply a reference to a changed fixture.
    context = {n for n in files if PurePosixPath(n).suffix.lower() in TEXT} if candidates else set()
    for name, data in blobs(repo, entries, sorted(context.union(to_read))):
        path = PurePosixPath(name)
        if (name in selected and path.suffix == ".py" and "examples" in path.parts[:-1]
                and not path.name.startswith("_") and path.with_suffix(".toml").name not in deck_names
                and not any(os.fsencode(deck) in data for deck in deck_names)):
            yield name, 1, "PAIR", "Provide a matching TOML deck or name the deck in the example"
        if name in selected:
            for code, line, msg in check_file(name, data):
                yield name, line, code, msg
        if candidates:
            for asset in referenced_assets(name, data, candidates, by_basename):
                del candidates[asset]
    for name, suffix in candidates.items():
        yield name, 1, "MEDIA" if suffix in MEDIA else "DATA", (
            "Document image source or generation command" if suffix in MEDIA else
            "No literal tracked reference found for this data file")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", default=".")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--base", help="scan files and commits since merge base")
    parser.add_argument("--max-blob-bytes", type=int, help="enforce a project-specific Git blob size limit")
    parser.add_argument("--author", help="expected human author for every commit in the selected range")
    parser.add_argument("--pr-body", type=Path)
    parser.add_argument("--coverage", type=Path, help="Cobertura XML")
    parser.add_argument("--review", type=Path, help="revision-bound scientific review JSON")
    parser.add_argument("--require-evidence", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        findings = sorted(scan(args))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ParseError, subprocess.CalledProcessError) as exc:
        print(f"Could not complete scan: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps([dict(path=p, line=n, code=c, message=m) for p, n, c, m in findings]))
    else:
        for p, n, c, m in findings:
            print(f"{p}:{n}: {c} {m}")
        print(f"{len(findings)} finding(s)")
    return int(bool(findings))


if __name__ == "__main__":
    sys.exit(main())
