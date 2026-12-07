"""Deterministic checks for public prose, tracked files, and Python examples."""

import ast
import re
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
    r"\s*\[?(?:Claude(?:\s+(?:Code|(?:Sonnet|Opus|Haiku)(?:[-\s][\d.]+)?))?|ChatGPT|"
    r"(?:OpenAI[ -]+)?Codex(?:\s+CLI)?|(?:GitHub[ -]+)?Copilot|OpenAI|Gemini(?:\s+CLI)?|"
    r"Cursor(?:\s+Agent)?|Windsurf|Aider|Cline|(?:Google\s+)?Antigravity|Devin\s+AI)"
    r"(?=\s*(?:[<\[\](:.,]|$))",
    re.IGNORECASE,
)
_AI_TRAILER_EMAIL = re.compile(r"\b(?:noreply|bot|codex|claude)@(?:anthropic|openai)\.com\b", re.IGNORECASE)
_TRAILER_PREFIX = re.compile(
    r"^\s*(?:[-*] +)?(?:[\w-]*(?:co-authored|authored|generated|assisted|signed-off)[\w-]*:|"
    r"(?:🤖\s*)?(?:generated|written|assisted)\s+(?:with|by)\s+)",
    re.IGNORECASE,
)
_PRIVATE_PATH = re.compile(
    r"(?<![\w/:])(?:/(?:Users|home|scratch|data2|pscratch|private/tmp|private/var/folders)/[\w.-]+|"
    r"[A-Z]:[\\/]+(?:Users|Documents and Settings)[\\/]+[\w.-]+)",
    re.IGNORECASE,
)
_FENCE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})(.*)$")
_INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
_SECOND_HEADING = re.compile(r"^[ ]{0,3}##[ \t]+(.+?)[ \t]*$")
_CLOSING_HEADING = re.compile(r"[ \t]+#+[ \t]*$")
_TOML_DEVICE = re.compile(r"^\s*device\s*=\s*(['\"])([^'\"]+)\1\s*(?:#.*)?$")
_ROUTINE_WARNING = re.compile(
    r"\b(?:using|running|selected|falling back|fallback|defaulting|default|progress|legacy|flags?)\b",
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
_PATH_PREFIXES = (b"/Users/", b"/users/", b"/home/", b"/scratch/", b"/data2/", b"/pscratch/", b"/private/", b":\\", b":/")
_EXAMPLE_PARAMETERS = {
    "atol", "beta", "device", "dt", "dtype", "input_file", "max_steps", "n_steps", "nfp", "niter",
    "ntheta", "ntor", "nzeta", "output_dir", "output_file", "rtol", "seed", "t_end", "t_final", "tol",
}


def check_prose(text: str, *, kind: str) -> list[Finding]:
    """Check Markdown, PR bodies, or commit messages with 1-based line numbers."""
    if kind not in {"markdown", "pr", "commit"}:
        raise ValueError(f"unknown prose kind {kind!r}")

    findings: list[Finding] = []
    headings: list[tuple[int, str]] = []
    filled_sections: set[int] = set()
    fence = ""
    in_comment = False
    for number, line in enumerate(text.splitlines(), 1):
        if not fence:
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
        heading = _SECOND_HEADING.match(line) if not fence else None
        if heading:
            headings.append((number, _CLOSING_HEADING.sub("", heading[1])))
        elif headings and line.strip() and not re.match(r"^\s*(?:#{1,6}\s|---+\s*$)", line):
            filled_sections.add(headings[-1][0])
        if fence:
            continue
        plain = _INLINE_CODE.sub("", line)
        match = _AI_TERMS.search(plain)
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
        trailer = _TRAILER_PREFIX.match(line)
        if trailer and (_AI_TRAILER.match(line, trailer.end()) or _AI_TRAILER_EMAIL.search(line, trailer.end())):
            findings.append(("ai-trailer", number, "Remove the AI attribution trailer."))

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


def check_file(path: str, data: bytes) -> list[Finding]:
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

    is_example = "examples" in file.parts[:-1]
    if suffix in {".md", ".markdown", ".rst"}:
        return check_prose(data.decode("utf-8", errors="replace"), kind="markdown")
    findings = []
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
    if suffix != ".py":
        return sorted(findings, key=lambda finding: (finding[1], finding[0]))
    if not is_example and not (
        b"warnings" in data
        or (b"device" in data and _DEVICE_TRIGGER.search(data))
    ):
        return findings

    try:
        tree = ast.parse(data, filename=path)
    except (SyntaxError, ValueError) as error:
        findings.append(("python-syntax", getattr(error, "lineno", None) or 1, "Python source could not be parsed."))
    else:
        findings.extend(_check_python(tree, is_example, not file.name.startswith("_")))
    return sorted(set(findings), key=lambda finding: (finding[1], finding[0], finding[2]))


def _check_python(tree: ast.Module, is_example: bool, public_name: bool) -> list[Finding]:
    aliases = {}
    relevant = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            _record_import(node, aliases)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Call, ast.Assign, ast.AnnAssign)) or (
            is_example and isinstance(node, (ast.Compare, ast.Name, ast.Attribute))
        ):
            relevant.append(node)
    findings = []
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


def _late_parameters(tree: ast.Module, aliases: dict[str, tuple[str, int]]) -> list[Finding]:
    findings = []
    assigned = set()
    started = False
    for node in tree.body:
        if _is_example_step(node) and not started:
            value = getattr(node, "value", None)
            setup_calls = {"pathlib.Path", "os.getenv", "os.environ.get"}
            started = not isinstance(value, ast.Call) or _dotted_name(value.func, aliases) not in setup_calls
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
