"""Deterministic checks for public prose, tracked files, and Python examples."""

import ast
import io
import re
import tokenize
from pathlib import PurePosixPath

Finding = tuple[str, int, str]

PR_HEADINGS = (
    "Context",
    "What changes",
    "Timings, Performance & Accuracy",
    "Pros & Cons",
    "What to review",
    "Follow-ups",
)

_AI_TERMS = re.compile(
    r"\b(?:delv(?:e|es|ed|ing)|leverag(?:e|es|ed|ing)|utiliz(?:e|es|ed|ing)|"
    r"robust(?:ly|ness)?|cutting-edge|seamless(?:ly)?|powerful|comprehensive(?:ly)?|it['’]s worth noting|in order to|"
    r"state-of-the-art|best-in-class|production-ready|flagship|headline|first-class|"
    r"demonstrably|pivotal|ecosystem|landscape|streamlin(?:e|es|ed|ing)|holistic|synergy|"
    r"moreover|furthermore|additionally)\b",
    re.IGNORECASE,
)
_EMOJI = re.compile(
    r"[\U0001F1E6-\U0001F1FF\U0001F300-\U0001F5FF\U0001F600-\U0001F64F"
    r"\U0001F680-\U0001F6FF\U0001F900-\U0001F9FF\U0001FA70-\U0001FAFF]"
    r"|[\u2600-\u27BF]\uFE0F|[\u2705\u274C\u26A0]|[0-9#*]\uFE0F?\u20E3"
)
_AI_TRAILER = re.compile(
    r"\s*\[?(?:(?:Anthropic|OpenAI|GitHub|Google)[ -]+)?"
    r"(?:Claude|ChatGPT|Codex|Copilot|OpenAI|Gemini|Cursor|Windsurf|Aider|Cline|Antigravity|Devin|"
    r"gpt[- ]?\d(?:[.-]\d+)*|(?:sonnet|opus|haiku|fable|astra|carbon)[- ]\d(?:[.-]\d+)*|"
    r"AI|LLMs?|(?:coding|sub)[ -]*agent|agent)"
    r"(?:[ -]+(?:AI|Code|CLI|Agent|Assistant|Sonnet|Opus|Haiku|Pro|Flash|Preview|Thinking|v?\d+(?:[.-]\d+)*))*"
    r"(?=\s*(?:[<\[\](:.,]|$))",
    re.IGNORECASE,
)
_BOT_MAILBOX = r"(?:noreply|bot|codex|claude)@(?:anthropic|openai)\.com"
_AI_TRAILER_EMAIL = re.compile(rf"\b{_BOT_MAILBOX}\b", re.IGNORECASE)
_REFERENCE_PATTERN = (
    r"\b(?:Claude|Codex|ChatGPT|Copilot|Gemini|Antigravity|Windsurf|Aider|Cline|Devin|OpenAI|"
    r"gpt[- ]?\d[\d.]*|(?:sonnet|opus|haiku|fable|astra|carbon)[- ]\d(?:[.-]\d)*|"
    r"artificial[ -]+intelligence|large[ -]+language[ -]+models?|"
    r"(?:ai|coding)[ -]+agents?|ai[ -]+(?:generated|assisted|written)|(?:sub|multi)[ -]*agents?|"
    rf"cursor(?:[ -]+(?:agent|ai)|\.com)?|AI|LLMs?|agents?|{_BOT_MAILBOX})\b"
)
_REFERENCE = re.compile(_REFERENCE_PATTERN, re.IGNORECASE)
REFERENCE_CANDIDATE = re.compile(_REFERENCE_PATTERN.encode("ascii"), re.IGNORECASE)
_TRAILER_PREFIX = re.compile(
    r"^\s*(?:<!--\s*|\.\.\s+)?(?:[-*>] +)*"
    r"(?:author:|[\w-]*(?:authored|generated|assisted|signed-off|reviewed|acked|tested|reported|suggested)[\w-]*:|"
    r"(?:🤖\s*)?(?:generated|written|assisted)\s+(?:with|by)\s+)",
    re.IGNORECASE,
)
_HUMAN_TRAILER = re.compile(
    r"\s*(?:[-*>] +)*(?:author|(?:co-authored|authored|signed-off|reviewed|acked|tested|reported|suggested)-by):"
    r"\s*(?P<name>[^<>]+)\s+<[^<>\s]+@[^<>\s]+>\s*$",
    re.IGNORECASE,
)
_AMBIGUOUS_NAMES = {"claude", "cline", "devin"}
_PRIVATE_PATH = re.compile(
    r"(?<![\w/:])(?:/(?:Users|scratch|data2|pscratch|private/tmp|private/var/folders)/[\w.-]+|"
    r"/home(?!/runner(?![\w.-]))/[\w.-]+|"
    r"[A-Z]:[\\/]+(?:Users|Documents and Settings)[\\/]+[\w.-]+)",
    re.IGNORECASE,
)
_PLACEHOLDER_TOKEN = re.compile(
    r"\b(?:[A-Z][A-Z0-9_]*_PLACEHOLDER|PLACEHOLDER_[A-Z0-9_]*[A-Z0-9]|"
    r"(?:TODO|TBD|FIXME)_[A-Z0-9_]*[A-Z0-9]|[A-Z][A-Z0-9_]*_(?:TODO|TBD|FIXME))\b"
)
_PLACEHOLDER_BYTES = re.compile(rb"(?:PLACEHOLDER|TODO_|TBD_|FIXME_|_TODO|_TBD|_FIXME)")
_UNCOMPRESSED_MEDIA = {".png", ".bmp", ".tif", ".tiff"}
UNCOMPRESSED_MEDIA_MAX_BYTES = 500_000
_NAMELIST_GROUP = re.compile(r"^[ \t]*&\w+", re.MULTILINE)
_NAMELIST_AI_KEY = re.compile(r"^[ \t]*ai[ \t]*(?:\([^)\n]*\))?[ \t]*=", re.IGNORECASE)
_FENCE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})(.*)$")
_INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
_SECOND_HEADING = re.compile(r"^[ ]{0,3}##[ \t]+(.+?)[ \t]*$")
_CLOSING_HEADING = re.compile(r"[ \t]+#+[ \t]*$")
_TOML_DEVICE = re.compile(r"^\s*device\s*=\s*(['\"])([^'\"]+)\1\s*(?:#.*)?$")
# A status message leads its sentence or clause with what is happening ("Using ...", "solve: falling
# back ...", "no window found; falling back ..."); the same words inside a clause ("... e.g. running
# Python from the checkout") describe a cause or a remedy.
_ROUTINE_WARNING = re.compile(
    r"(?:^|[,;:])\s*(?:using|running|selected|falling back|fallback|defaulting|default|progress|legacy|flags?)\b",
    re.IGNORECASE,
)
_EXCLAMATION = re.compile(r"(?<!\\)!(?=[\s\"'’”)]|$)")
_ADMONITION_MARKER = re.compile(r"^[ \t]*!!![ \t]+(?=[\w-]+(?:[ \t]|$))")
_GERUND_TAIL = re.compile(r",\s+(?:ensuring|highlighting)\b", re.IGNORECASE)
_NOT_JUST = re.compile(r"\bnot just\b", re.IGNORECASE)
_DEVICE_TRIGGER = re.compile(rb"\bdevice\s*(?::[^=\n]{1,120})?=\s*[rRuU]*['\"]")

_CACHES = {"__pycache__", ".cache", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".ipynb_checkpoints"}
_GENERATED_DIRS = {".venv", "venv", "build", "dist", "htmlcov", ".tox", ".nox"}
_GENERATED_FILES = {".DS_Store", ".coverage", "coverage.xml", "Thumbs.db"}
_GENERATED_SUFFIXES = {".log", ".pyc", ".pyo"}
_PLATFORM_VARIABLES = {"JAX_PLATFORM_NAME", "JAX_PLATFORMS"}
SOURCE_SUFFIXES = {".py", ".sh", ".bash", ".toml", ".yaml", ".yml", ".json", ".cfg", ".ini", ".txt", ".cff",
                   ".c", ".cc", ".cpp", ".cu", ".h", ".hpp", ".f", ".f90", ".jl"}
_HASH_COMMENTS = re.compile(r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|(?P<comment>\#[^\n]*)")
_FORTRAN_COMMENTS = re.compile(r"\"(?:\"\"|[^\"\n])*\"|'(?:''|[^'\n])*'|(?P<comment>![^\n]*)")
_C_COMMENTS = re.compile(r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|(?P<comment>//[^\n]*|/\*[\s\S]*?\*/)")
_SOURCE_COMMENTS = dict.fromkeys({".sh", ".bash", ".jl"}, _HASH_COMMENTS)
_SOURCE_COMMENTS.update(dict.fromkeys({".c", ".cc", ".cpp", ".cu", ".h", ".hpp"}, _C_COMMENTS))
_SOURCE_COMMENTS.update(dict.fromkeys({".f", ".f90"}, _FORTRAN_COMMENTS))
_PATH_PREFIXES = (b"/Users/", b"/users/", b"/home/", b"/scratch/", b"/data2/", b"/pscratch/", b"/private/", b":\\", b":/")
_EXAMPLE_PARAMETERS = {
    "atol", "beta", "device", "dt", "dtype", "input_file", "max_steps", "n_steps", "nfp", "niter",
    "ntheta", "ntor", "nzeta", "output_dir", "output_file", "rtol", "seed", "t_end", "t_final", "tol",
}


_CITATION = re.compile(r"\[[^\]]*\]\([^)\s]*\)|\*\*[^*]+\*\*|https?://\S+")
# A reference entry names its source by DOI, arXiv number or a year in parentheses.
_CITATION_MARK = re.compile(r"\bdoi(?::|\.org/)\s*10\.\d|\b10\.\d{4,9}/\S|\barXiv:\s*\d{4}\.\d|\((?:19|20)\d\d[a-z]?\)", re.I)
_CITED_TITLE = re.compile(r'"[^"]+"|“[^”]+”|(?<![*\w])\*(?![\s*])[^*]+?(?<!\s)\*(?![*\w])|(?<!\w)_(?!\s)[^_]+?(?<!\s)_(?!\w)')
_REFERENCE_HEADING = re.compile(r"^\s*(?:#{1,6}\s+)?(?:references|bibliography)\s*#*\s*$", re.I)
_MD_HEADING = re.compile(r"^\s{0,3}#{1,6}\s")
_RST_UNDERLINE = re.compile(r"^([=\-~^\"'`#*+:.])\1{2,}\s*$")


def _cited_titles(lines: list[str], reference_list: bool) -> list[str]:
    """Blank quoted and italic titles in reference entries; they quote the cited work."""
    masked = list(lines)
    in_section = False
    start = 0
    for number, line in enumerate([*lines, ""]):
        underline = number + 1 < len(lines) and line.strip() and _RST_UNDERLINE.match(lines[number + 1])
        if _MD_HEADING.match(line) or underline:
            in_section = bool(_REFERENCE_HEADING.match(line))
        if line.strip() and not _RST_UNDERLINE.match(line):
            continue
        entry = "\n".join(lines[start:number])
        if entry and (reference_list or in_section or _CITATION_MARK.search(entry)):
            blank = _CITED_TITLE.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), entry)
            masked[start:number] = blank.split("\n")
        start = number + 1
    return masked


def check_prose(text: str, *, kind: str, reference_list: bool = False) -> list[Finding]:
    """Check documentation, PR bodies, comments or commits with 1-based lines."""
    if kind not in {"markdown", "bibliography", "pr", "comment", "commit"}:
        raise ValueError(f"unknown prose kind {kind!r}")

    findings: list[Finding] = []
    headings: list[tuple[int, str]] = []
    filled_sections: set[int] = set()
    fence = ""
    in_comment = False
    lines = text.splitlines()
    if kind == "bibliography":
        # A credits file cites sources by their own titles and URLs.
        lines = [_CITATION.sub("", line) for line in lines]
    titles = _cited_titles(lines, reference_list) if kind == "markdown" else lines
    namelist = kind == "markdown" and _NAMELIST_GROUP.search(text) is not None
    for number, (line, title) in enumerate(zip(lines, titles), 1):
        finding = None if namelist and _NAMELIST_AI_KEY.match(line) else _reference_finding(number, line)
        if finding:
            findings.append(finding)
        if not fence:
            # Masked titles keep every column, so comments come out the same way.
            title = _without_html_comments(title, in_comment)[0]
            line, in_comment = _without_html_comments(line, in_comment)
        marker = _FENCE.match(line)
        if marker:
            prefix, rest = marker.groups()
            if not fence:
                fence = prefix
                continue
            if prefix.startswith(fence) and not rest.strip():
                fence = ""
                continue
        if _PRIVATE_PATH.search(line):
            findings.append(_path_finding(number))
        if _PLACEHOLDER_TOKEN.search(line):
            findings.append(_placeholder_finding(number))
        heading = _SECOND_HEADING.match(line) if not fence else None
        if heading:
            headings.append((number, _CLOSING_HEADING.sub("", heading[1])))
        elif headings and line.strip() and not re.match(r"^\s*(?:#{1,6}\s|---+\s*$)", line):
            filled_sections.add(headings[-1][0])
        if fence:
            continue
        plain = _INLINE_CODE.sub("", line)
        match = _AI_TERMS.search(_INLINE_CODE.sub("", title))
        if match:
            findings.append(("prose-term", number, f"Replace {match[0]!r} with concrete wording."))
        if "—" in plain:
            findings.append(("em-dash", number, "Use sentence punctuation in place of the em dash."))
        if _EMOJI.search(plain):
            findings.append(("emoji", number, "Remove the emoji from public prose."))
        if _EXCLAMATION.search(_ADMONITION_MARKER.sub("", plain)):
            findings.append(("exclamation", number, "Use neutral sentence punctuation."))
        if _GERUND_TAIL.search(plain):
            findings.append(("gerund-tail", number, "State the result directly in its own clause."))
        if _NOT_JUST.search(plain):
            findings.append(("not-just", number, "State the point directly."))

    if kind == "pr":
        if tuple(heading for _, heading in headings) != PR_HEADINGS:
            expected = " / ".join(PR_HEADINGS)
            findings.append(("pr-headings", 1, f"Use the six required level-two headings in order ({expected})."))
        findings.extend(
            ("pr-empty-section", number, f"Fill in the {heading!r} section.")
            for number, heading in headings
            if heading in PR_HEADINGS and number not in filled_sections
        )
    return sorted(findings, key=lambda finding: (finding[1], finding[0]))


def _reference_finding(number: int, line: str) -> Finding | None:
    trailer = _TRAILER_PREFIX.match(line)
    if trailer and (_AI_TRAILER.match(line, trailer.end()) or _AI_TRAILER_EMAIL.search(line, trailer.end())):
        return "ai-trailer", number, "Remove the automated attribution trailer."
    identity = _HUMAN_TRAILER.fullmatch(line)
    if identity:
        if any(match[0].lower() not in _AMBIGUOUS_NAMES for match in _REFERENCE.finditer(identity["name"])):
            return "ai-trailer", number, "Remove the automated attribution trailer."
        return None
    match = _REFERENCE.search(line)
    if match and match[0].lower() == "ai":  # a code span such as ``am/ai/ac`` names VMEC's iota profile
        match = _REFERENCE.search(_INLINE_CODE.sub("", line))
    if match:
        return "ai-reference", number, f"Remove the reference to {match[0]!r}."
    return None


_WORKFLOW_PATH = re.compile(r"\.github/workflows/[^/]+\.ya?ml", re.IGNORECASE)
_RUN_KEY = re.compile(r"^(?P<indent>\s*)(?:-\s+)?run:(?P<rest>.*)$")
_ASSIGNMENT = re.compile(r"^\s*(?:(?:export|local|readonly)\s+)?(?P<name>[A-Za-z_]\w*)=(?P<value>.+)$")
_SEARCH_COMMANDS = {"grep", "egrep", "fgrep", "rg"}
_READS_COMMITS = re.compile(r"\bgit\s+(?:log|show|rev-list|cat-file|interpret-trailers)\b")
_FAILS_JOB = re.compile(r"\bexit\s+[1-9]|::error")


_WORD = re.compile(r"(?:'[^']*'|\"(?:\\.|[^\"\\])*\"|\\.|[^\s'\"\\])+")


def _tokens(line: str) -> list[str]:
    """Split a shell line into words, keeping each word's quotes."""
    return _WORD.findall(line) if not _WORD.sub("", line).strip() else line.split()


def _search_patterns(line: str) -> list[str]:
    """Return the pattern arguments of grep, egrep, fgrep, rg and git log --grep on one shell line."""
    patterns, tokens, command = [], _tokens(line), False
    for index, token in enumerate(tokens):
        if token.startswith("--grep=") or token.startswith("--regexp="):
            patterns.append(token.partition("=")[2])
        elif token in {"--grep", "-e", "--regexp"} and index + 1 < len(tokens):
            patterns.append(tokens[index + 1])
        elif command and not token.startswith("-") and (index == 0 or tokens[index - 1] not in {"-e", "--regexp"}):
            patterns.append(token)
            command = False
        elif token in _SEARCH_COMMANDS:
            command = True
        elif token in {"|", "||", "&&", ";"}:
            command = False
    return patterns


def _run_blocks(lines: list[str]) -> list[range]:
    """Return the line ranges (0-based) of each workflow `run:` script."""
    blocks = []
    for start, line in enumerate(lines):
        key = _RUN_KEY.match(line)
        if not key:
            continue
        end = start + 1
        if key["rest"].strip()[:1] in {"|", ">"}:
            while end < len(lines) and (not lines[end].strip() or len(lines[end]) - len(lines[end].lstrip()) > len(key["indent"])):
                end += 1
            blocks.append(range(start + 1, end))
        else:
            blocks.append(range(start, end))
    return blocks


def _deny_pattern_lines(text: str) -> set[int]:
    """Return the 1-based lines that hold the pattern of a commit-message guard.

    A guard that forbids a term has to name it. A `run:` script is a guard when it reads
    commit messages (git log, show, rev-list, cat-file), matches them with grep, egrep, fgrep, rg
    or `git log --grep`, and fails the job (exit with a nonzero status or an ::error:: annotation).
    The pattern is either the matching command's own pattern argument or the shell variable
    that command expands as its pattern. Only the line carrying the pattern is exempt, and
    only if nothing else on it names a tool.
    """
    lines = text.splitlines()
    exempt = set()
    for block in _run_blocks(lines):
        script = "\n".join(lines[number] for number in block)
        if not (_READS_COMMITS.search(script) and _FAILS_JOB.search(script)):
            continue
        used = [pattern for number in block for pattern in _search_patterns(lines[number])]
        for number in block:
            line = lines[number]
            assignment = _ASSIGNMENT.match(line)
            if assignment:
                value, *rest = _tokens(assignment["value"])
                name = re.compile(rf"\$(?:{assignment['name']}\b|\{{{assignment['name']}[}}:#%/^,@*\[-])")
                if not rest and any(name.search(pattern) and not pattern.startswith("'") for pattern in used):
                    exempt.add(number + 1)
                continue
            patterns = _search_patterns(line)
            remainder = line
            for pattern in patterns:
                remainder = remainder.replace(pattern, "")
            if patterns and not _REFERENCE.search(remainder):
                exempt.add(number + 1)
    return exempt


def _without_html_comments(line: str, in_comment: bool) -> tuple[str, bool]:
    visible = []
    while line:
        marker = "-->" if in_comment else "<!--"
        before, found, line = line.partition(marker)
        if not in_comment:
            visible.append(before)
        if found:
            in_comment = not in_comment
    return "".join(visible), in_comment


def _path_finding(number: int) -> Finding:
    return "private-path", number, "Use a repository-relative path or a portable placeholder."


def _placeholder_finding(number: int) -> Finding:
    return "placeholder-token", number, "Replace the unresolved placeholder token with a concrete value."


def is_example_path(path: PurePosixPath) -> bool:
    """Return whether a path is a user example; test modules are never examples."""
    is_test = path.parts[0] == "tests" or path.name == "conftest.py" or path.name.startswith("test_")
    return "examples" in path.parts[:-1] and not is_test


def check_file(path: str, data: bytes, *, size: int | None = None) -> list[Finding]:
    """Check one repository-relative Git path and its tracked bytes."""
    file = PurePosixPath(path)
    suffix = file.suffix.lower()
    if suffix == ".gif":
        return [("gif", 1, "Keep GIFs out of the tracked files.")]
    if suffix == ".ipynb":
        return [("notebook", 1, "Keep Jupyter notebooks out of the tracked files.")]
    if (
        any(part in _CACHES | _GENERATED_DIRS or part.endswith(".egg-info") for part in file.parts[:-1])
        or file.name in _GENERATED_FILES
        or file.name.startswith(".coverage.")
        or suffix in _GENERATED_SUFFIXES
    ):
        return [("generated-artifact", 1, "Keep generated files out of the tracked files.")]
    blob_size = len(data) if size is None else size
    if suffix in _UNCOMPRESSED_MEDIA and blob_size > UNCOMPRESSED_MEDIA_MAX_BYTES:
        return [(
            "oversized-media",
            1,
            f"Compress {suffix} images to <= {UNCOMPRESSED_MEDIA_MAX_BYTES} bytes (use WebP or an optimized PNG).",
        )]

    is_example = is_example_path(file)
    if suffix in {".md", ".markdown", ".rst"}:
        # SOURCES.md in a skill is its bibliography: linked and bold titles are citations.
        kind = "bibliography" if file.name == "SOURCES.md" and "skills" in file.parts[:-1] else "markdown"
        # A file named references or bibliography is a list of cited works.
        reference_list = file.stem.lower() in {"references", "bibliography"}
        return check_prose(data.decode("utf-8", errors="replace"), kind=kind, reference_list=reference_list)
    findings = []
    has_reference = b"\0" not in data and REFERENCE_CANDIDATE.search(data) is not None
    if has_reference and suffix != ".py":
        text = data.decode("utf-8", errors="replace")
        exempt = _deny_pattern_lines(text) if _WORKFLOW_PATH.fullmatch(path) else set()
        findings.extend(_text_references(text, suffix, exempt))
    if b"\0" not in data and _PLACEHOLDER_BYTES.search(data):
        findings.extend(
            _placeholder_finding(number)
            for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1)
            if _PLACEHOLDER_TOKEN.search(line)
        )
    if suffix in SOURCE_SUFFIXES and any(prefix in data for prefix in _PATH_PREFIXES):
        findings.extend(
            _path_finding(number)
            for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1)
            if _PRIVATE_PATH.search(line)
        )
    if is_example and suffix == ".toml":
        findings.extend(
            ("device-default", number, "Use 'auto' as the default device.")
            for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1)
            if (setting := _TOML_DEVICE.fullmatch(line)) and setting[2] != "auto"
        )
    if is_example and file.name == "_settings.py":
        findings.append(("example-settings", 1, "Keep editable parameters at the top of each example."))
    if suffix != ".py":
        return sorted(findings, key=lambda finding: (finding[1], finding[0]))
    if not is_example and not (
        has_reference or b"warnings" in data
        or (b"device" in data and _DEVICE_TRIGGER.search(data))
    ):
        return sorted(findings, key=lambda finding: (finding[1], finding[0]))

    try:
        tree = ast.parse(data, filename=path)
    except (SyntaxError, ValueError) as error:
        findings.append(("python-syntax", getattr(error, "lineno", None) or 1, "Python source could not be parsed."))
    else:
        findings.extend(_check_python(tree, is_example, not file.name.startswith("_"), has_reference))
    if has_reference and any(b"#" in line and REFERENCE_CANDIDATE.search(line) for line in data.splitlines()):
        findings.extend(_python_comment_references(data))
    return sorted(set(findings), key=lambda finding: (finding[1], finding[0], finding[2]))


def _text_references(text: str, suffix: str, exempt: set[int] = frozenset()) -> list[Finding]:
    comments = _SOURCE_COMMENTS.get(suffix)
    if comments is None:
        found = _reference_lines(text, 1, namelist=_NAMELIST_GROUP.search(text) is not None)
        return [finding for finding in found if not (finding[0] == "ai-reference" and finding[1] in exempt)]

    findings = []
    offset, number = 0, 1
    for match in comments.finditer(text):
        number += text.count("\n", offset, match.start())
        offset = match.start()
        if match["comment"]:
            findings.extend(_reference_lines(match["comment"], number, strip_comment=True))
    return findings


def _reference_lines(
    text: str, start: int, *, strip_comment: bool = False, namelist: bool = False
) -> list[Finding]:
    findings = []
    for number, line in enumerate(text.splitlines(), start):
        if namelist and _NAMELIST_AI_KEY.match(line):
            continue
        if strip_comment:
            line = line.lstrip("#/* !\t")
        finding = _reference_finding(number, line)
        if finding:
            findings.append(finding)
    return findings


def _python_comment_references(data: bytes) -> list[Finding]:
    findings = []
    try:
        for token in tokenize.tokenize(io.BytesIO(data).readline):
            if token.type == tokenize.COMMENT:
                findings.extend(_reference_lines(token.string, token.start[0], strip_comment=True))
    except (SyntaxError, UnicodeError, tokenize.TokenError):
        pass
    return findings


def _check_python(tree: ast.Module, is_example: bool, public_name: bool, has_reference: bool) -> list[Finding]:
    aliases = {}
    relevant = []
    findings = []
    for node in ast.walk(tree):
        if has_reference and isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                findings.extend(_reference_lines(first.value.value, first.value.lineno))
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            _record_import(node, aliases)
            if is_example:
                modules = [a.name for a in node.names]
                if isinstance(node, ast.ImportFrom) and node.module:
                    modules.append(node.module)
                if any(module.split(".")[-1] == "_settings" for module in modules):
                    findings.append(("example-settings", node.lineno, "Keep editable parameters in the example."))
        elif is_example and isinstance(node, ast.If) and any(
            isinstance(term, ast.Name) and term.id == "__package__" for term in ast.walk(node.test)
        ):
            findings.append(("example-package-guard", node.lineno, "Use one import path in the flat example."))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Call, ast.Assign, ast.AnnAssign)) or (
            is_example and isinstance(node, (ast.Compare, ast.Name, ast.Attribute))
        ):
            relevant.append(node)
    if is_example:
        findings.extend(
            ("example-cli", line, "Use the example's configuration or edit parameters in the flat driver.")
            for name, line in aliases.values()
            if name.split(".")[0] == "argparse" or name == "sys.argv"
        )
    module_statements = set(tree.body)
    has_print = False
    for node in relevant:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if is_example and node.name == "main":
                findings.append(("example-main", node.lineno, "Write the example as a flat script."))
            arguments = node.args
            positions = arguments.posonlyargs + arguments.args
            defaults = list(zip(reversed(positions), reversed(arguments.defaults)))
            defaults.extend(zip(arguments.kwonlyargs, arguments.kw_defaults))
            for arg, default in defaults:
                _check_device(arg.arg, default, findings)
        if is_example and isinstance(node, ast.Compare) and _is_main_comparison(node):
            findings.append(("example-main", node.lineno, "Write the example as a flat script."))
        if is_example and isinstance(node, (ast.Name, ast.Attribute)) and _dotted_name(node, aliases) == "sys.argv":
            findings.append(("example-cli", node.lineno, "Use the example's configuration or edit parameters in the flat driver."))
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name) and node in module_statements:
                    _check_device(target.id, node.value, findings)
                if (
                    is_example and isinstance(target, ast.Subscript)
                    and _dotted_name(target.value, aliases) == "os.environ"
                    and _literal(target.slice) in _PLATFORM_VARIABLES
                ):
                    _check_device("device", node.value, findings)
        if isinstance(node, ast.Call):
            name = _dotted_name(node.func, aliases)
            _check_call(node, name, is_example, findings)
            has_print |= name in {"print", "builtins.print"}
    if is_example and public_name and not has_print:
        first_step = next((node for node in tree.body if _is_example_step(node)), None)
        if first_step:
            findings.append(("example-no-progress", first_step.lineno, "Report progress with normal print()."))
    if is_example and public_name:
        findings.extend(_late_parameters(tree, aliases))
    return findings


def _record_import(node: ast.Import | ast.ImportFrom, aliases: dict[str, tuple[str, int]]) -> None:
    if isinstance(node, ast.Import):
        for alias in node.names:
            local = alias.asname or alias.name.split(".")[0]
            aliases[local] = (alias.name if alias.asname else local, node.lineno)
    elif node.module and not node.level:
        for alias in node.names:
            aliases[alias.asname or alias.name] = (f"{node.module}.{alias.name}", node.lineno)


def _is_example_step(node: ast.stmt) -> bool:
    if isinstance(node, (ast.For, ast.While, ast.With, ast.Try)):
        return True
    return isinstance(node, (ast.Expr, ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Call)


_ARRAY_BUILDERS = {"array", "asarray", "linspace", "arange", "logspace", "geomspace", "zeros", "ones", "full", "eye"}
_PURE_CALLS = {
    *(f"{module}.{name}" for module in ("numpy", "jax.numpy") for name in _ARRAY_BUILDERS),
    "dict", "list", "tuple", "set", "frozenset", "range", "float", "int", "str", "bool", "complex",
    "pathlib.Path", "pathlib.Path.cwd", "tempfile.gettempdir", "os.getenv", "os.environ.get",
    "os.path.join", "os.path.dirname", "os.path.abspath", "time.time", "time.perf_counter", "time.monotonic",
}
_PATH_ATTRIBUTES = {"parent", "name", "stem", "suffix"}
_PATH_METHODS = {"with_name", "with_suffix", "joinpath", "resolve", "absolute"}
_CONFIG_CALLS = {
    "matplotlib.use", "matplotlib.rcParams.update", "matplotlib.pyplot.rcParams.update",
    "jax.config.update", "os.environ.setdefault",
}
_CONSTANT_MODULES = {"math", "numpy", "jax.numpy"}
_BANNER_CALLS = {"jax.devices", "jax.device_count", "jax.default_backend"}


def _late_parameters(tree: ast.Module, aliases: dict[str, tuple[str, int]]) -> list[Finding]:
    findings = []
    assigned = set()
    started = False
    for node in tree.body:
        if not started and _is_example_step(node):
            started = not _is_setup(node, aliases, assigned)
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        for target in targets:
            if not isinstance(target, ast.Name):
                continue
            name = target.id
            value = node.value
            if isinstance(value, ast.UnaryOp) and isinstance(value.op, (ast.UAdd, ast.USub)):
                value = value.operand
            literal = isinstance(value, ast.Constant) and isinstance(value.value, (str, int, float))
            if started and name not in assigned and literal and (name.isupper() or name in _EXAMPLE_PARAMETERS):
                findings.append(("example-late-parameter", node.lineno, f"Move the {name!r} parameter before the run steps."))
            assigned.add(name)
    return findings


def _is_setup(node: ast.stmt, aliases: dict[str, tuple[str, int]], parameters: set[str]) -> bool:
    if isinstance(node, ast.Try):
        handlers = [statement for handler in node.handlers for statement in handler.body]
        return all(isinstance(statement, (ast.Import, ast.ImportFrom)) for statement in node.body) and all(
            isinstance(statement, (ast.Import, ast.ImportFrom, ast.Pass, ast.Raise))
            or isinstance(statement, ast.Assign) and _is_pure(statement.value, aliases, parameters)
            for statement in handlers + node.orelse + node.finalbody
        )
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
        name = _dotted_name(node.value.func, aliases)
        arguments = [*node.value.args, *(keyword.value for keyword in node.value.keywords)]
        banner = name in {"print", "builtins.print"}
        return (banner or name in _CONFIG_CALLS) and all(
            _is_pure(argument, aliases, parameters, banner) for argument in arguments
        )
    if isinstance(node, (ast.Assign, ast.AnnAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        return all(
            isinstance(target, ast.Name)
            or isinstance(target, ast.Subscript) and _dotted_name(target.value, aliases) == "os.environ"
            for target in targets
        ) and _is_pure(node.value, aliases, parameters)
    return False


def _is_pure(
    node: ast.AST | None, aliases: dict[str, tuple[str, int]], parameters: set[str], banner: bool = False
) -> bool:
    def pure(child: ast.AST | None) -> bool:
        return _is_pure(child, aliases, parameters, banner)

    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.Name):
        return node.id in parameters or node.id == "__file__"
    if isinstance(node, ast.Attribute):
        if node.attr == "__version__" and banner or _dotted_name(node, aliases) == "os.environ":
            return True
        return _dotted_name(node.value, aliases) in _CONSTANT_MODULES or (
            node.attr in _PATH_ATTRIBUTES and pure(node.value)
        )
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return all(map(pure, node.elts))
    if isinstance(node, ast.Dict):
        return all(map(pure, [*node.keys, *node.values]))
    if isinstance(node, ast.BinOp):
        return pure(node.left) and pure(node.right)
    if isinstance(node, ast.UnaryOp):
        return pure(node.operand)
    if isinstance(node, ast.JoinedStr):
        return all(pure(part.value) if isinstance(part, ast.FormattedValue) else True for part in node.values)
    if isinstance(node, ast.Subscript):
        return pure(node.value) and pure(node.slice)
    if isinstance(node, ast.Slice):
        return all(part is None or pure(part) for part in (node.lower, node.upper, node.step))
    if isinstance(node, ast.Call):
        arguments = [*node.args, *(keyword.value for keyword in node.keywords)]
        function = node.func
        path_method = isinstance(function, ast.Attribute) and function.attr in _PATH_METHODS and pure(function.value)
        name = _dotted_name(function, aliases)
        allowed = path_method or name in _PURE_CALLS or banner and name in _BANNER_CALLS
        return allowed and all(map(pure, arguments))
    return False


def _dotted_name(node: ast.AST, aliases: dict[str, tuple[str, int]]) -> str:
    if isinstance(node, ast.Name):
        return aliases.get(node.id, (node.id, 0))[0]
    if isinstance(node, ast.Attribute):
        return f"{_dotted_name(node.value, aliases)}.{node.attr}"
    return ""


def _literal(node: ast.AST | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _is_main_comparison(node: ast.Compare) -> bool:
    values = [node.left, *node.comparators]
    return any(isinstance(value, ast.Name) and value.id == "__name__" for value in values) and any(
        _literal(value) == "__main__" for value in values
    )


def _check_device(name: str, value: ast.AST | None, findings: list[Finding]) -> None:
    device = _literal(value)
    if value is not None and name == "device" and device and device != "auto":
        findings.append(("device-default", value.lineno, "Use 'auto' as the default device."))


def _check_call(
    node: ast.Call,
    name: str,
    is_example: bool,
    findings: list[Finding],
) -> None:
    if name == "warnings.warn" and _is_routine_warning(node):
        findings.append(("routine-warning", node.lineno, "Use ordinary status output for routine execution."))
    if not is_example:
        return
    if name in {"print", "builtins.print"} and any(
        keyword.arg == "flush" and isinstance(keyword.value, ast.Constant) and keyword.value.value is True
        for keyword in node.keywords
    ):
        findings.append(("print-flush", node.lineno, "Use normal print() without flush=True."))
    if name.startswith(("tqdm.", "rich.progress.")) or name == "tqdm":
        findings.append(("example-progress", node.lineno, "Report progress with normal print()."))
    if name == "logging.warning" and _is_routine_warning(node):
        findings.append(("routine-warning", node.lineno, "Report routine status with normal print()."))
    if len(node.args) >= 2 and (
        (name == "jax.config.update" and _literal(node.args[0]) in {"jax_platform_name", "jax_platforms"})
        or (name in {"os.environ.setdefault", "os.putenv"} and _literal(node.args[0]) in _PLATFORM_VARIABLES)
    ):
        _check_device("device", node.args[1], findings)


def _is_routine_warning(node: ast.Call) -> bool:
    parameters = {item.arg: item.value for item in node.keywords}
    category = node.args[1] if len(node.args) > 1 else parameters.get("category")
    message = node.args[0] if node.args else parameters.get("message")
    if isinstance(message, ast.Call):
        category = message.func
        message = message.args[0] if message.args else None
    if category is not None and _dotted_name(category, {}) not in {
        "RuntimeWarning", "UserWarning", "builtins.RuntimeWarning", "builtins.UserWarning",
    }:
        return False
    if isinstance(message, ast.JoinedStr):
        text = " ".join(_literal(value) or "" for value in message.values)
    else:
        text = _literal(message) or ""
    return bool(_ROUTINE_WARNING.search(text))
