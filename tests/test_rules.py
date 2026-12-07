import pytest

from uwplasma_check.rules import PR_HEADINGS, check_file, check_prose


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
def test_agent_trailer_names_are_checked_without_rejecting_prose_mentions(agent):
    message = f"Compare output from {agent}\n\nCo-authored-by: {agent} <agent@example.org>"

    assert locations(check_prose(message, kind="commit")) == [("ai-trailer", 3)]


def test_trailers_preserve_human_coauthors_and_catch_known_bot_addresses():
    message = (
        "Preserve prior authorship\n\n"
        "Co-authored-by: Claude Example <claude@example.org>\n"
        "Co-authored-by: Alex Cline <alex@openai.com>\n"
        "Co-authored-by: Agent <noreply@anthropic.com>\n"
    )

    assert locations(check_prose(message, kind="commit")) == [("ai-trailer", 5)]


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
'''
    assert locations(check_file("src/solver.py", data)) == [
        ("routine-warning", 2), ("routine-warning", 3), ("routine-warning", 6),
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
