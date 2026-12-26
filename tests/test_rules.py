import pytest

from uwplasma_check.rules import PR_HEADINGS, UNCOMPRESSED_MEDIA_MAX_BYTES, check_file, check_prose


def locations(findings):
    return [(rule, line) for rule, line, _ in findings]


def test_pr_headings_accept_rendered_headings_and_ignore_examples():
    body = "\n\n".join(f"## {heading} ##\n\nMeasured on four ranks." for heading in PR_HEADINGS)
    body = "# Title\n<!--\n## Hidden\n-->\n```md\n## Sample\n```\n" + body + "\n### Details\n"

    assert check_prose(body, kind="pr") == []


@pytest.mark.parametrize("bad_headings", [PR_HEADINGS[:-1], PR_HEADINGS[::-1], (*PR_HEADINGS, "Results")])
def test_pr_headings_must_be_exact_and_ordered(bad_headings):
    body = "\n".join(f"## {heading}\nMeasured on four ranks." for heading in bad_headings)

    assert locations(check_prose(body, kind="pr")) == [("pr-headings", 1)]


def test_pr_sections_must_contain_visible_content():
    body = "\n".join(f"## {heading}\n<!-- Add content here -->" for heading in PR_HEADINGS)

    assert locations(check_prose(body, kind="pr")) == [("pr-empty-section", line) for line in range(1, 12, 2)]


def test_scans_prose_style_but_ignores_markdown_images_and_inline_code():
    body = (
        "The run converged!\n"
        "We used a finer grid, ensuring four cells across the layer.\n"
        "It is not just faster, it also uses less memory.\n"
        "![Field plot](plot.png)\n"
        "In Python, use `!=`.\n"
        "Move data from /private/tmp/" "session, /data2/" "runs, or /pscratch/" "user.\n"
        "!!! note\n"
        '!!! warning "Check the output!"\n'
    )
    assert locations(check_prose(body, kind="markdown")) == [
        ("exclamation", 1),
        ("gerund-tail", 2),
        ("not-just", 3),
        ("private-path", 6),
        ("exclamation", 8),
    ]


def test_prose_checks_results_in_line_order():
    text = (
        "We leverage a more robust fit.\n"
        "CPU time — 2 s ✅\n"
        "The copy is at `/Users/" "mira/src/run.toml`.\n"
        "Co-authored-by: Claude Code <noreply@anthropic.com>\n"
        "Signed-off-by: Ada <ada@example.org>\n"
        "Context: Evaluated ChatGPT latency.\n"
    )

    assert locations(check_prose(text, kind="commit")) == [
        ("prose-term", 1),
        ("em-dash", 2),
        ("emoji", 2),
        ("private-path", 3),
        ("ai-trailer", 4),
        ("ai-reference", 6),
    ]


def test_prose_understands_code_comments_and_portable_paths():
    text = (
        "Use `robust` and ``token=`—` `` in $HOME/project.\n"
        "The reference is at https://host.example/home/alex/data.\n"
        "<!-- very comprehensive -->The calculation converged.\n"
        "~~~text\n"
        "--—-- ✅ robust\n"
        "/data2/" "scratch/clusteruser/input.toml\n"
        "~~~\n"
        "Copy input to /home/$USER/run.\n"
        "GitHub Copilot is a product name.\n"
        "🤖 Generated with [Claude Code](https://example.com).\n"
        "Copy input from C:\\Users\\" "mira\\run.toml.\n"
    )

    assert locations(check_prose(text, kind="markdown")) == [
        ("private-path", 6),
        ("ai-reference", 9),
        ("ai-trailer", 10),
        ("emoji", 10),
        ("private-path", 11),
    ]
    assert locations(check_prose("Add device selection\n\n# A robust default", kind="commit")) == [("prose-term", 3)]
    with pytest.raises(ValueError, match="unknown prose kind"):
        check_prose("Text", kind="email")


@pytest.mark.parametrize(
    "agent", ["Copilot", "GitHub-Copilot[bot]", "Cursor Agent", "Gemini CLI", "Aider", "Windsurf", "Antigravity"]
)
def test_agent_trailer_names_and_prose_mentions_are_checked(agent):
    message = f"Compare output from {agent}\n\nCo-authored-by: {agent} <agent@example.org>"

    assert locations(check_prose(message, kind="commit")) == [("ai-reference", 1), ("ai-trailer", 3)]


def test_trailers_preserve_human_coauthors_and_catch_known_bot_addresses():
    message = (
        "Preserve prior authorship\n\n"
        "Co-authored-by: Claude Example <claude@example.org>\n"
        "Co-authored-by: Alex Cline <alex@openai.com>\n"
        "Co-authored-by: Agent <noreply@anthropic.com>\n"
        "Reviewed-by: Claude Code <automation@example.org>\n"
        "Reviewed-by: Ada <ada@example.org>\n"
    )

    assert locations(check_prose(message, kind="commit")) == [("ai-trailer", 5), ("ai-trailer", 6)]


def test_email_only_trailers_are_checked_in_source_comments_and_documentation():
    account = "noreply@anthropic.com"
    assert locations(check_file("src/setup.py", f"# Co-authored-by: <{account}>\n".encode())) == [
        ("ai-trailer", 1),
    ]
    assert locations(check_file("README", f"Co-authored-by: <{account}>\n".encode())) == [("ai-trailer", 1)]


@pytest.mark.parametrize(
    "trailer",
    ["Co-authored-by: GPT-5", "Reviewed-by: Anthropic Claude", "Reviewed-by: Gemini 2", "Co-authored-by: Claude Code Agent",
     "Tested-by: Claude", "Suggested-by: Claude", "Acked-by: Claude", "Co-authored-by: The ChatGPT Tool",
     "Reviewed-by: Research LLM Team"],
)
def test_recognized_trailer_models_and_roles_are_not_treated_as_human_identity(trailer):
    assert locations(check_prose(f"{trailer} <human@example.org>", kind="commit")) == [("ai-trailer", 1)]


@pytest.mark.parametrize(
    "reference",
    ["Claude", "Codex", "ChatGPT", "Copilot", "Gemini", "Antigravity", "Cursor", "Windsurf", "Aider", "Cline",
     "Devin", "LLM", "AI", "AI agent", "coding agent", "subagent", "multi-agent", "AI-generated", "AI-assisted",
     "gpt-6.2", "sonnet-5-5", "reviewed by an agent", "agents", "agent", "llm", "ai", "cursor",
     "artificial intelligence", "large language models"],
)
def test_public_comment_catches_reference_forms(reference):
    assert locations(check_prose(f"We used {reference} in this change.", kind="comment")) == [("ai-reference", 1)]


def test_documentation_catches_references_in_hidden_markdown_rst_and_pr_content():
    body = "\n\n".join(f"## {heading}\n\nMeasured on four ranks." for heading in PR_HEADINGS)
    body += "\n<!-- reviewed by Gemini -->\n```sh\ncodex --help\n```\nUse `copilot` for generation."
    first = len(body.splitlines()) - 4
    assert locations(check_prose(body, kind="pr")) == [
        ("ai-reference", first), ("ai-reference", first + 2), ("ai-reference", first + 4),
    ]
    assert locations(check_file("docs/repro.rst", b"Source\n======\n\n.. Processed using ChatGPT")) == [
        ("ai-reference", 4),
    ]


def test_python_catches_comments_and_docstrings_but_ignores_identifiers_and_values():
    code = b'''"""Weighting operator.

This was reviewed by Gemini.
"""
cursor = sql.cursor()
name = "Cursor"
flag = "# Antigravity"
# Originally prototyped by Aider.
class Solver:
    """A solver drafted by a coding agent."""
    def run(self):
        """Numerical solve."""
        pass  # Co-authored-by: Copilot <example@example.org>
'''
    assert locations(check_file("src/solver.py", code)) == [
        ("ai-reference", 3), ("ai-reference", 8), ("ai-reference", 10), ("ai-trailer", 13),
    ]


def test_python_comments_are_checked_even_when_ast_parsing_fails():
    code = b"invalid =\n# reviewed by Devin\n"
    assert locations(check_file("src/solver.py", code)) == [("python-syntax", 1), ("ai-reference", 2)]


@pytest.mark.parametrize("path", ["notes.txt", "report.html", "CHANGELOG", "machine.dat"])
def test_unclassified_text_is_checked_but_binary_is_ignored(path):
    assert locations(check_file(path, b"Reviewed by a large LLM.\n")) == [("ai-reference", 1)]
    assert check_file(path, b"\0Reviewed by a large LLM.\n") == []


@pytest.mark.parametrize("path", ["ci.sh", "script.jl"])
def test_hash_comments_are_checked_without_treating_quoted_hash_as_comment(path):
    data = b'update = "# generated using Codex"\n# Generated using Codex\n'
    assert locations(check_file(path, data)) == [("ai-reference", 2)]


@pytest.mark.parametrize("path", ["workflow.yaml", "tool.toml", "setup.cfg", "options.json"])
def test_structured_text_names_and_values_are_checked(path):
    data = b'name: "Generated with Copilot"\n# Reviewed by Gemini\n'
    assert locations(check_file(path, data)) == [("ai-reference", 1), ("ai-reference", 2)]


def test_c_like_block_and_line_comments_use_source_line_numbers():
    code = b'char *s = "// Claude";\n/*\n * reviewed by Claude\n */\n// used ChatGPT\n'
    assert locations(check_file("src/kernel.c", code)) == [("ai-reference", 3), ("ai-reference", 5)]


@pytest.mark.parametrize(
    ("path", "rule"),
    [
        ("plots/old.GIF", "gif"),
        ("examples/wave.IPYNB", "notebook"),
        ("cache/__pycache__/module.pyc", "generated-artifact"),
        ("dist/package.whl", "generated-artifact"),
        ("src/module.egg-info/PKG-INFO", "generated-artifact"),
        ("examples/.DS_Store", "generated-artifact"),
        (".coverage.machine.abc", "generated-artifact"),
        ("run.LOG", "generated-artifact"),
    ],
)
def test_categorical_generated_artifacts(path, rule):
    assert locations(check_file(path, b"")) == [(rule, 1)]


@pytest.mark.parametrize("path", ["tests/data/solver.nc", "docs/images/field.png", "tests/fixture.npz"])
def test_possible_scientific_inputs_are_left_to_the_repository_check(path):
    assert check_file(path, b"\x80\xff") == []


def test_markdown_is_checked_and_accepts_invalid_utf8():
    assert locations(check_file("README.md", b"\xffThe runtime improved.\nA robust method")) == [("prose-term", 2)]


def test_flat_python_example_checks_ast_and_import_aliases():
    data = b'''import argparse as ap
import builtins as b
import sys as system
from sys import argv as args
from tqdm.auto import tqdm as bar
import warnings as warning_tools
from jax import config
import os as operating_system

if "__main__" == __name__:
    b.print(system.argv, args, flush=True)

async def main():
    return list(bar(range(10)))

warning_tools.warn("Falling back to CPU")
config.update("jax_platform_name", "cpu")
operating_system.environ["JAX_PLATFORMS"] = "cpu"
operating_system.environ.setdefault("JAX_PLATFORM_NAME", "gpu")
device: str = "gpu"
'''

    assert locations(check_file("examples/solvers/wave.py", data)) == [
        ("example-cli", 1),
        ("example-cli", 4),
        ("example-main", 10),
        ("example-cli", 11),
        ("print-flush", 11),
        ("example-main", 13),
        ("example-progress", 14),
        ("routine-warning", 16),
        ("device-default", 17),
        ("device-default", 18),
        ("device-default", 19),
        ("device-default", 20),
        ("example-late-parameter", 20),
    ]


def test_accepts_flat_driver_and_valid_python_outside_examples():
    data = b'''import warnings
from .tqdm import loop

device = "auto"
print("Playing a recorded if __name__ == '__main__' example")
warnings.warn("This argument is deprecated", DeprecationWarning)
for index in range(10):
    print(index, flush=False)
'''
    assert check_file("examples/wave.py", data) == []
    assert check_file("src/tool.py", b"def main(device='auto'):\n    return tuple()\n") == []
    assert check_file("src/tool.py", b"def main():\n    print('Ready')\n") == []


def test_flushing_is_allowed_outside_examples():
    data = b"import warnings\nprint('Ready', flush=True)\n"

    assert check_file("src/tool.py", data) == []
    assert locations(check_file("examples/tool.py", data)) == [("print-flush", 2)]


def test_python_signature_device_defaults_and_unparseable_source():
    code = b'''def solve(device="cpu", /, quiet=True): ...
class Solver:
    def __call__(self, *, device="gpu", mode): ...
    def update(self, *, device): ...
'''
    assert locations(check_file("src/device.py", code)) == [("device-default", 1), ("device-default", 3)]
    assert locations(check_file("examples/wave.py", b"this = ")) == [("python-syntax", 1)]


def test_toml_defaults_only_in_examples():
    data = b'device = "cpu" # force\n[solver]\ndevice = \'auto\'\nother_device = "cpu"\n'

    assert locations(check_file("examples/wave.toml", data)) == [("device-default", 1)]
    assert check_file("tests/fixture.toml", data) == []


def test_runnable_examples_need_print_and_can_use_nested_directories():
    assert locations(check_file("examples/solvers/wave.py", b"result = run_solver()")) == [("example-no-progress", 1)]
    assert locations(check_file("examples/solvers/sweep.py", b"for value in values:\n    save(value)")) == [
        ("example-no-progress", 1),
    ]
    assert check_file("examples/solvers/wave.py", b"print(run_solver())") == []
    assert check_file("examples/helpers.py", b"def solve():\n    return run_solver()") == []
    assert check_file("examples/_helpers.py", b"DATA_DIR = Path('data')") == []


def test_routine_warnings_in_library_code_and_actionable_warnings():
    data = b'''from warnings import warn as alert
alert(f"Using the legacy flag {flag}", RuntimeWarning)
alert(message="Default value applied", category=UserWarning)
alert("The calculation did not converge", RuntimeWarning)
alert("The legacy flag will be removed", DeprecationWarning)
alert(UserWarning("Using the default value"))
alert("solve: falling back to the CPU", RuntimeWarning)
alert("no stationary window found; falling back to auto selection", RuntimeWarning)
alert(f"ky={ky} is between rows, using the larger", RuntimeWarning)
alert("The import was shadowed (e.g. running Python from the checkout); fix sys.path", RuntimeWarning)
'''
    assert locations(check_file("src/solver.py", data)) == [
        ("routine-warning", 2), ("routine-warning", 3), ("routine-warning", 6), ("routine-warning", 7),
        ("routine-warning", 8), ("routine-warning", 9),
    ]
    assert locations(check_file("examples/wave.py", b"import logging\nlogging.warning('Running the solver')")) == [
        ("example-no-progress", 2),
        ("routine-warning", 2),
    ]


def test_default_checks_do_not_execute_code():
    data = b'''def factory():
    raise RuntimeError("Should never run")
device = "gpu"
factory().run()
'''

    assert locations(check_file("src/solver.py", data)) == [("device-default", 3)]


@pytest.mark.parametrize("path", ["src/solver.py", "solver.toml", "solver.ini", "scripts/solver.sh"])
def test_private_paths_in_source_and_configuration(path):
    data = (
        b'input_file = "reference.nc"\n'
        b'output_dir = "/home/' b'human/run"\n'
        b'windows_dir = "C:\\\\Users\\\\' b'human\\\\run"\n'
        b'portable = "$HOME/run"\n'
    )

    assert locations(check_file(path, data)) == [("private-path", 2), ("private-path", 3)]


def test_flags_late_literal_parameters_but_allows_computed_intermediates_and_reassignments():
    data = b'''from pathlib import Path
data_dir = Path("data")
N_STEPS = 40
print("Running")
value = run_solver()
dt = -0.5
rtol = abs(value) * 1e-6
N_STEPS = 20
status = "done"
'''

    assert locations(check_file("examples/driver.py", data)) == [("example-late-parameter", 6)]


@pytest.mark.parametrize("key", ["AI", "ai", "AI(0:5)", "  AI (0:10) "])
def test_namelist_assignment_key_is_not_a_reference(key):
    data = f"&INDATA\n  {key} = 0.9 -0.65\n/\n".encode()

    assert check_file("examples/vmec/input.circular_tokamak", data) == []


def test_namelist_exemption_is_limited_to_assignment_keys_in_namelist_files():
    namelist = b"&INDATA\n  AI = 0.9\n  ! drafted with AI help\n  note = AI\n/\n"
    assert locations(check_file("input.case", namelist)) == [("ai-reference", 3), ("ai-reference", 4)]
    assert locations(check_file("input.case", b"AI = 0.9\nAI is used here.\n")) == [
        ("ai-reference", 1), ("ai-reference", 2),
    ]


@pytest.mark.parametrize(("path", "start", "end"), [("docs/profiles.md", "```text\n", "```\n"), ("input.case", "", "")])
def test_namelist_exemption_is_the_same_in_documentation_and_in_decks(path, start, end):
    deck = start + "&INDATA\n  AI = 0.9 -0.65  ! iota(s) = AI(0) + AI(1)*s\n  AI(0:1) = 0.9 -0.65\n/\n" + end
    assert check_file(path, deck.encode()) == []
    mention = deck + "AI wrote this page.\n"
    assert locations(check_file(path, mention.encode())) == [("ai-reference", mention.count("\n"))]
    assert locations(check_file(path, b"AI = 0.9\n")) == [("ai-reference", 1)]


def test_namelist_exemption_does_not_reach_comments():
    assert locations(check_prose("&INDATA\n  AI = 0.9\n/\n", kind="comment")) == [("ai-reference", 2)]


def test_ai_in_a_code_span_is_the_vmec_profile_not_a_reference():
    code = b'"""The ``am/ai/ac`` profiles; ``ai`` is the iota profile."""\n# set `ai` from the deck\nx = 1\n'
    assert check_file("pkg/profiles.py", code) == []
    assert locations(check_prose("The ``ai`` profile was tuned with AI help.", kind="comment")) == [("ai-reference", 1)]
    assert locations(check_prose("Written with ``Claude``.", kind="comment")) == [("ai-reference", 1)]


@pytest.mark.parametrize(
    "path",
    ["tests/integration/examples/test_run.py", "tests/examples/helper.py", "pkg/examples/test_run.py",
     "pkg/examples/conftest.py"],
)
def test_test_modules_under_examples_are_not_examples(path):
    data = b"result = run_solver()\nif __name__ == '__main__':\n    main()\n"

    assert check_file(path, data) == []
    assert locations(check_file("examples/run.py", data)) != []


def test_hosted_runner_path_is_public_but_real_home_directories_are_private():
    data = (
        b'ok = "/home/' b'runner/work/repo"\n'
        b'ok_bare = "/home/' b'runner"\n'
        b'bad = "/home/' b'runner2/data"\n'
        b'bad_user = "/home/' b'human/run"\n'
        b'bad_mac = "/Users/' b'human/run"\n'
    )

    assert locations(check_file("tests/test_paths.py", data)) == [("private-path", 3), ("private-path", 4), ("private-path", 5)]
    assert check_prose("Runs in /home/" "runner/work.\n", kind="comment") == []


@pytest.mark.parametrize(
    ("setup", "late"),
    [
        ("SURFACES = np.linspace(0.1, 1.0, 4)", True),
        ("SURFACES = np.linspace(0.1, load_radius(), 4)", False),
        ("MODES = np.array([[1, 0], [1, 1]])", True),
        ("MODES = np.array(read_modes())", False),
        ("ANGLES = jnp.arange(0, 2 * np.pi, 0.1)", True),
        ("ANGLES = jnp.cumsum(jnp.ones(4))", False),
        ("WEIGHTS = np.full(3, 0.5) + np.zeros(3) * np.ones(3)", True),
        ("WEIGHTS = np.random.default_rng(0).random(3)", False),
        ("GRID = dict(ns=11, mpol=NFP + 1, labels=list(range(3)))", True),
        ("GRID = dict(ns=11, boundary=Boundary())", False),
        ('GRID = dict(ns=-NFP, first=(NFP, 3)[0], modes={1, 2}, axes={"r": 1})', True),
        ("GRID = dict(first=solve(NFP)[0])", False),
        ("SHELLS = tuple([0.1, 0.5, 0.9][1:NFP])", True),
        ("SHELLS = tuple(load()[1:])", False),
        ("OUTPUT = Path.cwd()", True),
        ("OUTPUT = Path.home()", False),
        ('OUTPUT = os.path.join(os.path.dirname(__file__), "out")', True),
        ('OUTPUT = os.path.join(os.listdir(".")[0], "out")', False),
        ("START = time.perf_counter()", True),
        ("START = time.sleep(1)", False),
        ('plt.rcParams.update({"font.size": 18})', True),
        ("plt.rcParams.update(load_style())", False),
        ("OUTPUT = Path(__file__)", True),
        ("OUTPUT = Path(__file__).read_text()", False),
        ('OUTPUT = (Path(__file__).parent / "out").resolve().with_suffix(".h5")', True),
        ('OUTPUT = Path(locate()).with_suffix(".h5")', False),
        ('os.environ["XLA_FLAGS"] = str(NFP)', True),
        ('os.environ["XLA_FLAGS"] = threads()', False),
        ('os.environ.setdefault("JAX_ENABLE_X64", "1")', True),
        ('os.environ.setdefault("JAX_ENABLE_X64", flag())', False),
        ('matplotlib.use("Agg")', True),
        ("matplotlib.use(choose_backend())", False),
        ('jax.config.update("jax_enable_x64", True)', True),
        ("jax.config.update(*options())", False),
        ('print(f"Example with NFP = {NFP}")', True),
        ('print(f"Initial value = {solve(NFP)}")', False),
        ('print("JAX", jax.__version__, jax.devices(), jax.device_count(), jax.default_backend())', True),
        ("print(jax.devices()[0].platform, jax.jit(abs)(1))", False),
        ("START = jax.devices()", False),
        ('WOUT = Path(os.environ["WOUT"]).resolve()', True),
        ('WOUT = Path(os.environ.get("WOUT", "wout.nc")).resolve()', True),
        ('WOUT = Path(os.environ[locate()]).resolve()', False),
        ("try:\n    import optax\nexcept ImportError:\n    optax = None", True),
        ("try:\n    import optax\nexcept ImportError:\n    optax = install()", False),
        ('try:\n    import optax\nexcept ImportError:\n    raise SystemExit("pip install optax")', True),
        ("try:\n    run = solve(NFP)\nexcept ImportError:\n    pass", False),
    ],
)
def test_late_parameter_skips_setup_but_not_run_steps(setup, late):
    data = f'''import os
import time
import matplotlib.pyplot as plt
import jax
import jax.numpy as jnp
import matplotlib
import numpy as np
from pathlib import Path
NFP = 2
{setup}
ASPECT = 6.0
'''.encode()
    found = locations(check_file("examples/driver.py", data))
    assert (("example-late-parameter", data.decode().count("\n")) in found) is not late


def test_late_parameter_flags_parameters_after_object_construction_or_solve():
    data = b'''import numpy as np
import vmex as vj
SURFACES = np.linspace(0.1, 1.0, 4)
INPUT = "input.QA"
GC_BUDGET = FastIonBudget()
PARAMETER_STEP = 0.02
inp = vj.VmecInput.from_file(INPUT)
DISTANCE = 0.25
print("Solved")
INK2 = "#52514e"
'''

    assert locations(check_file("examples/driver.py", data)) == [
        ("example-late-parameter", 6),
        ("example-late-parameter", 8),
        ("example-late-parameter", 10),
    ]


def test_skill_sources_file_cites_titles_and_links():
    data = (
        "| [Signs of AI writing](https://example.org/Signs_of_AI_writing) | MIT |\n"
        "1. **conorbronsdon/avoid-ai-writing.** Tiered thresholds.\n"
        "See https://example.org/ai-policy for details.\n"
        "Written with an AI tool — robust.\n"
    ).encode()
    assert [code for code, _, _ in check_file("skills/plain-prose/SOURCES.md", data)] == [
        "ai-reference", "em-dash", "prose-term"]
    assert len(check_file("docs/SOURCES.md", data)) > 3


def test_cited_titles_are_quotations_in_reference_entries():
    def terms(path, text):
        return [line for code, line, _ in check_file(path, text.encode()) if code == "prose-term"]

    entries = (
        '1. A. Author, “Exponential Scaling:\n   Robust Boundary Optimization,” arXiv:2509.16320 (2025).\n\n'
        '2. B. Author, "Holistic design," Nucl. Fusion 61, 1 (2021).\n\n'
        "3. C. Author, *A powerful method*, doi:10.1063/1.873240.\n\n"
        "4. D. Author, _Pivotal results_, J. Plasma Phys. (2019).\n\n"
        "5. E. Author, Robust results, J. Plasma Phys. (2019).\n"
    )
    # Unquoted words on a reference line are still the project's prose.
    assert terms("docs/notes.rst", entries) == [10]
    assert terms("docs/project/references.rst", "F. Author, “A robust solver,” preprint.\n") == []
    assert terms("docs/bibliography.md", "F. Author, “A robust solver,” preprint.\n") == []
    section = "Intro\n=====\n\n“Robust” is quoted in prose.\n\nReferences\n----------\n\nF. Author, “A robust solver,” preprint.\n"
    assert terms("docs/theory.rst", section) == [4]
    markdown = "# Notes\n\n“A robust claim.”\n\n## Bibliography\n\nF. Author, *A robust solver*.\n\n# Next\n\nG, “robust”.\n"
    assert terms("docs/theory.md", markdown) == [3, 11]
    assert terms("docs/theory.md", "Uses a robust solver and *robust* checks (2020).\n") == [1]


GUARD = """\
jobs:
  commit-trailers:
    steps:
      - name: Reject assistant authorship trailers
        run: |
          set -euo pipefail
          pattern='co-?authored-by:.*(claude|codex)|noreply@anthropic\\.com'
          while read -r sha; do
            if git log -1 --format=%B "$sha" | grep -Eiq "$pattern"; then
              echo "::error::commit $sha credits an assistant"
              exit 1
            fi
          done < <(git rev-list "$BASE..$HEAD")
"""
WORKFLOW = ".github/workflows/ci.yml"


def test_commit_trailer_guard_may_name_the_tools_it_rejects():
    assert check_file(WORKFLOW, GUARD.encode()) == []
    assert check_file(".github/workflows/ci.yaml", GUARD.encode()) == []


@pytest.mark.parametrize(
    "run",
    [
        "git log --format=%B -E --grep='generated with Claude' && exit 1",
        "git log --format=%B --grep 'Codex' | grep . && exit 1",
        "git log --format=%B | grep -E -e 'Copilot' && exit 3",
        "git log --format=%B | grep -iq --regexp='Gemini' && exit 1",
        "git log --format=%B | ! grep -iq 'Gemini' || echo \"::error::trailer\"",
    ],
)
def test_direct_search_pattern_of_a_failing_commit_guard_is_exempt(run):
    assert check_file(WORKFLOW, f"steps:\n  - run: {run}\n".encode()) == []


def test_guard_variable_forms_and_unbalanced_quotes():
    script = (
        "steps:\n  - run: |\n      git log -1 > msg\n      export banned=\"Claude|Codex\"\n"
        "      grep -E \"${banned}\" msg && exit 1\n"
    )
    assert check_file(WORKFLOW, script.encode()) == []
    broken = "steps:\n  - run: git log | grep -E 'it's Claude' && exit 1\n"
    assert locations(check_file(WORKFLOW, broken.encode())) == [("ai-reference", 2)]


@pytest.mark.parametrize(
    "line",
    [
        "          # Reject trailers naming Claude.",
        "          echo \"Claude trailers are rejected\"",
        "          banned='Claude'",
    ],
)
def test_workflow_lines_that_only_mention_a_tool_stay_flagged(line):
    guard = GUARD.replace("          set -euo pipefail\n", f"          set -euo pipefail\n{line}\n")
    assert locations(check_file(WORKFLOW, guard.encode())) == [("ai-reference", 7)]


def test_workflow_step_name_that_mentions_a_tool_stays_flagged():
    guard = GUARD.replace("Reject assistant authorship trailers", "Reject Claude authorship trailers")
    assert locations(check_file(WORKFLOW, guard.encode())) == [("ai-reference", 4)]


def test_guard_without_commit_reading_or_failure_keeps_its_findings():
    no_commits = "steps:\n  - run: grep -rEi 'Claude' docs && exit 1\n"
    no_failure = "steps:\n  - run: git log | grep -Ei 'Claude' || true\n"
    other_args = "steps:\n  - run: |\n      pattern='Claude'\n      git log | grep -E x \"$pattern\" && exit 1\n"
    unused = "steps:\n  - run: |\n      pattern='Claude'\n      git log | grep -E x && exit 1\n"
    single = "steps:\n  - run: |\n      pattern='Claude'\n      git log | grep -E '$pattern' && exit 1\n"
    for text in (no_commits, no_failure, other_args, unused, single):
        assert [rule for rule, _, _ in check_file(WORKFLOW, text.encode())] == ["ai-reference"], text


def test_exemption_covers_only_the_pattern_in_workflow_files():
    twice = GUARD + "          grep -Ei 'Claude' x; echo Claude\n"
    assert locations(check_file(WORKFLOW, twice.encode())) == [("ai-reference", 14)]
    for path in ("ci.yml", "scripts/check.yml", ".github/workflows/ci.txt", ".github/ci.yml", "docs/guard.txt"):
        assert [rule for rule, _, _ in check_file(path, GUARD.encode())] == ["ai-reference"], path
    trailer = GUARD + "          Co-Authored-By: Claude <noreply@anthropic.com>\n"
    assert ("ai-trailer", 14) in locations(check_file(WORKFLOW, trailer.encode()))


def test_placeholder_tokens_flagged_without_false_positives_on_normal_words():
    doc = (
        "Use a portable placeholder in examples.\n"
        "<!-- " + "TODO_" + "NUMBER -->\n"
        "Speedup is " + "CROSSOVER_" + "PLACEHOLDER on 4 GPUs.\n"
        "```python\n"
        "tol = " + "TBD_" + "VALUE\n"
        "```\n"
        "Keep REVIEWED_COMMIT_SHA and todo_list and TODO: note.\n"
    )
    assert locations(check_prose(doc, kind="markdown")) == [
        ("placeholder-token", 3),
        ("placeholder-token", 5),
    ]
    code = (
        "placeholder = 'input.toml'\n"
        "# TODO: tighten tolerance later\n"
        "val = " + "FIXME_" + "TOL\n"
        "ref = '" + "PLACEHOLDER_" + "DOI'\n"
    ).encode()
    assert locations(check_file("src/solver.py", code)) == [
        ("placeholder-token", 3),
        ("placeholder-token", 4),
    ]
    assert check_file("data.bin", b"\x00" + b"TODO_" + b"NUMBER") == []


@pytest.mark.parametrize("suffix", [".png", ".bmp", ".tif", ".tiff"])
def test_oversized_uncompressed_raster_media_is_flagged(suffix):
    path = f"docs/figure{suffix}"
    assert check_file(path, b"x" * UNCOMPRESSED_MEDIA_MAX_BYTES) == []
    assert locations(check_file(path, b"x" * (UNCOMPRESSED_MEDIA_MAX_BYTES + 1))) == [("oversized-media", 1)]
    assert check_file(path, b"", size=UNCOMPRESSED_MEDIA_MAX_BYTES + 1) == [
        ("oversized-media", 1, f"Compress {suffix} images to <= {UNCOMPRESSED_MEDIA_MAX_BYTES} bytes (use WebP or an optimized PNG).")
    ]


def test_compressed_media_formats_are_not_flagged_by_raster_size_rule():
    assert check_file("docs/figure.webp", b"x" * (UNCOMPRESSED_MEDIA_MAX_BYTES + 1)) == []
    assert check_file("docs/movie.webm", b"x" * (UNCOMPRESSED_MEDIA_MAX_BYTES + 1)) == []
