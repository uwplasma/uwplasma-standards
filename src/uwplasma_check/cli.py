"""Read committed Git objects without executing code from the inspected tree."""

import argparse
import ast
import json
import os
import posixpath
import re
import subprocess
import sys
import tempfile
from fnmatch import fnmatchcase
import tomllib
from pathlib import Path, PurePosixPath
from xml.etree.ElementTree import ParseError

from .evidence import coverage_result, review_result
from .readme import compare, is_readme, review_section
from .rules import SOURCE_SUFFIXES, check_file, check_prose, is_example_path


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
MEDIA = {".png", ".webp", ".bmp", ".tif", ".tiff"}
BINARY_SUFFIXES = MEDIA | {
    ".jpg", ".jpeg", ".gif", ".pdf", ".ico", ".zip", ".whl", ".gz", ".xz", ".bz2",
    ".npz", ".npy", ".nc", ".netcdf", ".h5", ".hdf5", ".ttf", ".woff", ".woff2",
    ".mp4", ".webm", ".mov", ".so", ".dylib", ".dll", ".pyc",
}
DOCUMENTS = {".md", ".markdown", ".rst", ".txt", ".tex", ".html", ".htm", ".adoc", ".org"}
TEXT = SOURCE_SUFFIXES | DOCUMENTS | {
    ".in", ".input", ".nml", ".f95", ".m", ".r", ".js", ".jsx", ".ts", ".tsx", ".xml", ".css",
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
# A glob such as data/*.npz in package data, MANIFEST.in or docs. It needs a
# directory or a literal name prefix, so a bare *.npz does not match every file.
PATTERN = re.compile(
    rb"(?<![\w./*?-])((?:[\w.-]+/)*[\w.*?-]*[*?][\w.*?-]*\.(?:"
    + b"|".join(os.fsencode(suffix[1:]) for suffix in sorted(DATA | MEDIA))
    + rb"))(?![\w-])",
    re.I,
)
STRING = re.compile(rb"[\"']([\w.-]{3,})[\"']")
STEM_BREAK = re.compile(r"[_-]")


def package_of(path):
    parts = path.parts[1:] if path.parts[0] == "src" else path.parts
    return parts[0] if len(parts) > 1 else None


def loader_prefix(path, literals, data):
    # A loader builds the name from a fixed stem, as in f"{STEM}{suffix}.npz".
    # Count it when a Python file in the same package formats a name into that
    # file type and holds the stem, or the stem up to a _ or -, as a string.
    if not re.search(rb"(?:\}|%s)" + re.escape(os.fsencode(path.suffix)) + rb"[\"']", data):
        return False
    stem = path.name[:-len(path.suffix)]
    ends = [match.start() for match in STEM_BREAK.finditer(stem)] + [len(stem)]
    return any(stem[:end] in literals for end in ends)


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


GLOB_CALL = re.compile(rb"\.r?glob\(")
PATH_TYPES = {"Path", "PurePath", "PurePosixPath"}


def path_globs(name, data):
    # A script can list files with (RESULTS / "scaling").glob("*.json"), where
    # RESULTS is a module-level constant built from literals, Path(__file__) and
    # other such constants. Resolve those to repository directories. A path that
    # depends on anything else stays unknown, and so does a glob in the root.
    if not name.endswith(".py") or not GLOB_CALL.search(data):
        return []
    try:
        tree = ast.parse(data)
    except (SyntaxError, ValueError):
        return []
    source = tuple(PurePosixPath(name).parts)
    constants = {}
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        for target in targets:
            if isinstance(target, ast.Name):
                # A name bound twice has no single value.
                constants[target.id] = None if target.id in constants else _path_value(node.value, constants, source)
    globs = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {"glob", "rglob"}
                and len(node.args) == 1 and not node.keywords and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)):
            folder = _path_value(node.func.value, constants, source)
            pattern = node.args[0].value.split("/")
            recursive = node.func.attr == "rglob" or pattern[0] == "**"
            if pattern[0] == "**":
                pattern = pattern[1:]
            # A bare * walks every file, so the file name needs a literal part such as .json.
            if (isinstance(folder, tuple) and folder and pattern and "**" not in pattern and "" not in pattern
                    and re.sub(r"\[[^]]*\]|[*?.]", "", pattern[-1])):
                globs.append((folder, pattern, recursive))
    return globs


def _join(parts, text):
    if text.startswith("/"):
        return None
    for part in text.split("/"):
        if part == "..":
            if not parts:
                return None
            parts = parts[:-1]
        elif part not in {"", "."}:
            parts += (part,)
    return parts


def _path_value(node, constants, source):
    # Return a repository path as a tuple of parts, a string, or None if unknown.
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return constants.get(node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left, right = (_path_value(side, constants, source) for side in (node.left, node.right))
        return _join(left, right) if isinstance(left, tuple) and isinstance(right, str) else None
    if isinstance(node, ast.Attribute) and node.attr == "parent":
        value = _path_value(node.value, constants, source)
        return value[:-1] if isinstance(value, tuple) and value else None
    if (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "parents"
            and isinstance(node.slice, ast.Constant) and type(node.slice.value) is int and node.slice.value >= 0):
        value = _path_value(node.value.value, constants, source)
        up = node.slice.value + 1
        return value[:-up] if isinstance(value, tuple) and len(value) >= up else None
    if not isinstance(node, ast.Call) or node.keywords:
        return None
    func = node.func
    if isinstance(func, ast.Attribute) and func.attr in {"resolve", "absolute"} and not node.args:
        value = _path_value(func.value, constants, source)
        return value if isinstance(value, tuple) else None
    if isinstance(func, ast.Attribute) and func.attr == "joinpath":
        value = _path_value(func.value, constants, source)
        for arg in node.args:
            text = _path_value(arg, constants, source)
            value = _join(value, text) if isinstance(value, tuple) and isinstance(text, str) else None
        return value
    callee = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else None
    if callee in PATH_TYPES and len(node.args) == 1:
        arg = node.args[0]
        if isinstance(arg, ast.Name) and arg.id == "__file__":
            return source
        text = _path_value(arg, constants, source)
        return _join((), text) if isinstance(text, str) else None
    return None


def glob_matches(parts, folder, pattern, recursive):
    rest = parts[len(folder):]
    if parts[:len(folder)] != folder or len(rest) < len(pattern) or (len(rest) > len(pattern) and not recursive):
        return False
    return all(fnmatchcase(part, glob) for part, glob in zip(rest[-len(pattern):], pattern))


def referenced_assets(name, data, assets, references):
    yield from literal_uses(name, data, assets, references)
    patterns = [os.fsdecode(m[1]) for m in PATTERN.finditer(data)]
    patterns = [p for p in patterns if "/" in p or p[0] not in "*?"]
    globs = path_globs(name, data)
    source = PurePosixPath(name)
    literals = package = None
    if source.suffix == ".py":
        package = package_of(source)
        if package:
            literals = {os.fsdecode(m[1]) for m in STRING.finditer(data)}
    if not patterns and not literals and not globs:
        return
    for path in list(assets):
        asset = PurePosixPath(path)
        if path == name:
            continue
        if any(asset.match(pattern) for pattern in patterns) or any(
                glob_matches(asset.parts, *glob) for glob in globs) or (
                literals and package_of(asset) == package and loader_prefix(asset, literals, data)):
            yield path


def literal_uses(name, data, assets, references):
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
                    yield path
            break


def example_decks(repo, entries):
    tomls = {name for name in entries if name.endswith(".toml") and
             PurePosixPath(name).name not in {"pyproject.toml", "ruff.toml", ".ruff.toml"}}
    decks = set()
    for name in tomls:
        path = PurePosixPath(name)
        if not is_example_path(path):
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
                    decks.update(tomls.intersection(map(posixpath.normpath, tokens)))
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
    if start:
        yield from readme_findings(repo, start, head, entries, changed, args.pr_body)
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
            for code, line, msg in check_file(name, b"", size=entries[name][1]):
                yield name, line, code, msg
    decks = example_decks(repo, entries) if any(
        n.endswith(".py") and is_example_path(PurePosixPath(n)) for n in selected
    ) else set()
    # Context outside the diff can supply a reference to a changed fixture.
    context = {n for n in files if PurePosixPath(n).suffix.lower() in TEXT} if candidates else set()
    for name, data in blobs(repo, entries, sorted(context.union(to_read))):
        path = PurePosixPath(name)
        if (decks and name in selected and path.suffix == ".py" and is_example_path(path)
                and not path.name.startswith("_") and str(path.with_suffix(".toml")) not in decks
                and not any(posixpath.normpath(ref) in decks or posixpath.normpath(path.parent / ref) in decks
                            for ref in map(os.fsdecode, re.findall(rb"[\w./-]+\.toml\b", data)))):
            yield name, 1, "PAIR", "Provide a matching TOML deck or name the deck in the example"
        if name in selected:
            for code, line, msg in check_file(name, data):
                yield name, line, code, msg
        if candidates:
            for asset in set(referenced_assets(name, data, candidates, references)):
                del candidates[asset]
    for name, suffix in candidates.items():
        yield name, 1, "MEDIA" if suffix in MEDIA else "DATA", (
            "No tracked file uses this " + ("image" if suffix in MEDIA else "data file")
            + "; refer to it from code, docs or configuration, or remove it")


def readme_findings(repo, start, head, entries, changed, pr_body):
    # A README keeps its figures, movies, sections and linked files unless the
    # change replaces them or the PR body names them under What to review.
    before = snapshot(repo, start)
    readmes = sorted(name for name in before if is_readme(name))
    if not readmes or not any(is_readme(name) or name not in entries for name in changed):
        return
    renames = {}
    status = iter(os.fsdecode(git(repo, "diff", "-M", "--name-status", "-z", start, head)).split("\0"))
    for code in status:
        path = next(status, "")
        if code.startswith(("R", "C")):
            renames[path] = next(status)
    review = review_section(pr_body.read_text(encoding="utf-8")) if pr_body else ""
    for name, data in blobs(repo, before, readmes):
        folder = PurePosixPath(name).parent
        after = name if name in entries else next(
            (other for other in sorted(entries) if is_readme(other) and PurePosixPath(other).parent == folder), None)
        text = b"".join(data for _, data in blobs(repo, entries, [after])) if after else b""
        for line, message in compare(name, data.decode(errors="replace"), text.decode(errors="replace"),
                                     before.keys(), entries.keys(), renames, review):
            yield name, line, "README", message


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
