"""Read committed Git objects without executing code from the inspected tree."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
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
BINARY_SUFFIXES = MEDIA | {
    ".jpg", ".jpeg", ".gif", ".pdf", ".ico", ".zip", ".whl", ".gz", ".xz", ".bz2",
    ".npz", ".npy", ".nc", ".netcdf", ".h5", ".hdf5", ".ttf", ".woff", ".woff2",
    ".mp4", ".mov", ".so", ".dylib", ".dll", ".pyc",
}
PROVENANCE_TEXT = {".md", ".markdown", ".rst", ".txt", ".tex", ".html", ".htm", ".adoc", ".org"}
TEXT = SOURCE_SUFFIXES | PROVENANCE_TEXT | {
    ".in", ".input", ".nml", ".f95", ".m", ".r", ".js", ".jsx", ".ts", ".tsx", ".xml",
}
JSON_CONFIG_NAMES = {
    "package.json", "package-lock.json", "composer.json", "deno.json", "tsconfig.json",
    "jsconfig.json", "pyrightconfig.json", "CMakePresets.json", "codemeta.json", ".zenodo.json", "renovate.json",
    "release-please-config.json", ".release-please-manifest.json", ".devcontainer.json",
    ".babelrc.json", ".eslintrc.json", ".markdownlint.json", ".prettierrc.json", ".stylelintrc.json",
}
JSON_CONFIG_PATHS = {
    (".vscode", "settings.json"), (".vscode", "extensions.json"), (".vscode", "launch.json"),
    (".vscode", "tasks.json"), (".devcontainer", "devcontainer.json"),
}
REFERENCE_CHAR = rb"[\w.\x80-\xff+-]"
REFERENCE_START = re.compile(REFERENCE_CHAR)
REFERENCE = re.compile(
    rb"(?<!" + REFERENCE_CHAR + rb")" + REFERENCE_CHAR + rb"*\.(?:"
    + b"|".join(os.fsencode(suffix[1:]) for suffix in sorted(DATA | MEDIA))
    + rb")(?![\w\x80-\xff+-]|\.[\w\x80-\xff])",
    re.I,
)
PROVENANCE = re.compile(rb"source|provenance|generat|reproduc|benchmark", re.I)


def reference_index(by_basename):
    # Index by the final filename token, then check the complete literal basename.
    # This avoids searching each source file separately for every tracked asset.
    index = {}
    for basename, paths in by_basename.items():
        match = next((item for item in REFERENCE.finditer(basename) if item.end() == len(basename)), None)
        if match:
            index.setdefault(match[0], []).append((basename, paths))
    for entries in index.values():
        entries.sort(key=lambda item: -len(item[0]))
    return index


def referenced_assets(name, data, assets, references):
    is_document = PurePosixPath(name).suffix.lower() in PROVENANCE_TEXT
    for match in REFERENCE.finditer(data):
        for basename, paths in references.get(match[0], ()):
            end = match.end()
            start = end - len(basename)
            if start < 0 or not data.startswith(basename, start, end):
                continue
            if start and REFERENCE_START.match(data, start - 1):
                continue
            for path in paths:
                if path != name and path in assets and (len(paths) == 1 or os.fsencode(path) in data):
                    if assets[path] in DATA or (is_document and PROVENANCE.search(data)):
                        yield path
            break


def example_decks(repo, entries):
    tomls = {name for name in entries if name.endswith(".toml") and
             PurePosixPath(name).name not in {"pyproject.toml", "ruff.toml", ".ruff.toml"}}
    decks = set()
    for name in tomls:
        path = PurePosixPath(name)
        if "examples" not in path.parts[:-1]:
            continue
        if path.name == "settings.toml" and str(path.with_name("_settings.py")) in entries:
            continue
        decks.add(name)
    # Some commands store their example inputs outside examples/. Look for an
    # actual invocation with a tracked input, not just a registered command.
    if tomls - decks and "pyproject.toml" in entries:
        manifest = git(repo, "cat-file", "blob", entries["pyproject.toml"][0])
        scripts = tomllib.loads(manifest.decode()).get("project", {}).get("scripts", {})
        if scripts:
            commands = "|".join(re.escape(command) for command in scripts)
            invocation = re.compile(r"^\s*(?:\$\s+)?(?:" + commands + r")\s+([^\n]+)", re.M)
            readmes = sorted(n for n in entries if n.lower() in {"readme.md", "readme.rst", "readme.txt", "readme"})
            for _, data in blobs(repo, entries, readmes):
                for arguments in invocation.findall(data.decode(errors="replace")):
                    tokens = re.findall(r"[\w./-]+\.toml\b", arguments.partition("#")[0])
                    decks.update(str(PurePosixPath(token)) for token in tokens if str(PurePosixPath(token)) in tomls)
    return decks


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
        for identity in {author, committer}:
            if re.search(r"(?:claude|codex|copilot|chatgpt|gemini|antigravity|cursor|windsurf|aider|cline|devin)\[bot\]|<(?:noreply|bot|codex|claude)@(?:anthropic|openai)\.com>", identity, re.I):
                yield commit, 1, "AI-IDENTITY", "Review automated attribution in commit metadata"
        for code, line, msg in check_prose(body, kind="commit"):
            yield commit, line, code, msg
    for path, rules in ((args.pr_body, lambda p: check_prose(p.read_text(encoding="utf-8"), kind="pr")),
                        (args.coverage, coverage_result),
                        (args.review, lambda p: review_result(p, head, files, changed if args.base else files))):
        if path:
            for code, line, msg in rules(path):
                yield path.name, line, code, msg
    for path in args.comment:
        for code, line, msg in check_prose(path.read_text(encoding="utf-8"), kind="comment"):
            yield path.name, line, code, msg
    assets = {}
    by_basename = {}
    for name in files:
        path = PurePosixPath(name)
        suffix = path.suffix.lower()
        is_config = path.name in JSON_CONFIG_NAMES or path.parts[-2:] in JSON_CONFIG_PATHS
        if suffix in DATA | MEDIA and not is_config:
            assets[name] = suffix
            by_basename.setdefault(os.fsencode(path.name), []).append(name)
    references = reference_index(by_basename)
    candidates = {name: assets[name] for name in assets.keys() & selected}
    changed_text = {name for name in changed if PurePosixPath(name).suffix.lower() in TEXT}
    # Recheck unchanged assets whose references may be removed by this diff.
    if start and assets and changed_text:
        before = snapshot(repo, start)
        for name, data in blobs(repo, before, sorted(changed_text & before.keys())):
            for asset in referenced_assets(name, data, assets, references):
                candidates[asset] = assets[asset]
    to_read = []
    for name in sorted(selected):
        path = PurePosixPath(name)
        suffix = path.suffix.lower()
        if args.max_blob_bytes and entries[name][1] > args.max_blob_bytes:
            yield name, 1, "SIZE", f"Blob exceeds configured limit of {args.max_blob_bytes} bytes"
        if suffix not in BINARY_SUFFIXES:
            to_read.append(name)
        else:
            for code, line, msg in check_file(name, b""):
                yield name, line, code, msg
    decks = example_decks(repo, entries) if any(
        n.endswith(".py") and "examples" in PurePosixPath(n).parts[:-1] for n in selected
    ) else set()
    # Context outside the diff can supply a reference to a changed fixture.
    context = {n for n in files if PurePosixPath(n).suffix.lower() in TEXT} if candidates else set()
    for name, data in blobs(repo, entries, sorted(context.union(to_read))):
        path = PurePosixPath(name)
        if (decks and name in selected and path.suffix == ".py" and "examples" in path.parts[:-1]
                and not path.name.startswith("_") and str(path.with_suffix(".toml")) not in decks
                and not any(str(PurePosixPath(os.fsdecode(token))) in decks or str(path.parent / os.fsdecode(token)) in decks
                            for token in re.findall(rb"[\w./-]+\.toml\b", data))):
            yield name, 1, "PAIR", "Provide a matching TOML deck or name the deck in the example"
        if name in selected:
            for code, line, msg in check_file(name, data):
                yield name, line, code, msg
        if candidates:
            for asset in referenced_assets(name, data, candidates, references):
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
    parser.add_argument("--comment", action="append", type=Path, default=[], metavar="FILE",
                        help="check public comment text (repeat for multiple files)")
    parser.add_argument("--coverage", type=Path, help="Cobertura XML")
    parser.add_argument("--review", type=Path, help="revision-bound scientific review JSON")
    parser.add_argument("--require-evidence", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        findings = sorted(scan(args))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ParseError, subprocess.CalledProcessError) as exc:
        detail = "Git command failed; check the repository and revisions" if isinstance(exc, subprocess.CalledProcessError) else ascii(str(exc))
        print(f"Could not complete scan: {detail}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps([dict(path=p, line=n, code=c, message=m) for p, n, c, m in findings]))
    else:
        for p, n, c, m in findings:
            print(f"./{ascii(p)[1:-1]}:{n}: {c} {ascii(m)[1:-1]}")
        print(f"{len(findings)} finding(s)")
    return int(bool(findings))


if __name__ == "__main__":
    sys.exit(main())
