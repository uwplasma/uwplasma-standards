import json
import subprocess

import pytest

from uwplasma_check.cli import main
from uwplasma_check.readme import compare, parse

BASE = """# Tool

[![tests](https://github.com/o/r/actions/workflows/t.yml/badge.svg)](https://github.com/o/r/actions)
<img src="https://img.shields.io/pypi/v/tool" alt="version">
![Overview](docs/overview.webp)

## Install

<video src="docs/demo.mp4"></video>

```sh
## not a heading
```

## Results

![Scaling](docs/scaling.png)
[Movie](docs/run.mp4) and the [script](docs/scaling.py#L3).

### Benchmarks

See [the data](docs/bench.csv), [the site](https://example.org) and [below](#install).
"""


def git(root, *args):
    return subprocess.check_output(["git", "-C", root, *args], text=True).strip()


def commit(root, message):
    git(root, "add", "-A")
    git(root, "-c", "commit.gpgsign=false", "commit", "-qm", message)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Tester")
    git(tmp_path, "config", "user.email", "tester@example.org")
    (tmp_path / "docs").mkdir()
    for name in ["overview.webp", "demo.mp4", "scaling.png", "run.mp4", "scaling.py", "bench.csv"]:
        (tmp_path / "docs" / name).write_text(name)
    (tmp_path / "README.md").write_text(BASE)
    commit(tmp_path, "Add documentation")
    return tmp_path


def lost(repo, capsys, body=None):
    args = [str(repo), "--base", "HEAD~1", "--json"]
    if body is not None:
        (repo.parent / "body.md").write_text(body)
        args += ["--pr-body", str(repo.parent / "body.md")]
    main(args)
    return [row["message"].split("'")[1] for row in json.loads(capsys.readouterr().out) if row["code"] == "README"]


def test_parse_finds_figures_movies_headings_and_local_links():
    media, headings, links = parse("README.md", BASE)
    assert [(target, section) for target, _, section in media] == [
        ("docs/overview.webp", ""), ("docs/demo.mp4", "Install"),
        ("docs/scaling.png", "Results"), ("docs/run.mp4", "Results")]
    assert [title for title, _ in headings] == ["Install", "Results", "Benchmarks"]
    assert [target for target, _ in links] == ["docs/scaling.py", "docs/bench.csv"]
    media, headings, _ = parse("docs/README.rst", ".. figure:: plot.png\n\n# Top\n\n#### Deep\n")
    assert media == [("docs/plot.png", 1, "")] and headings == []


def test_removed_figures_sections_and_files_are_named(repo, capsys):
    text = BASE.replace("![Overview](docs/overview.webp)\n", "").replace("### Benchmarks\n", "")
    text = text.replace('<video src="docs/demo.mp4"></video>', "").replace("[Movie](docs/run.mp4) and the ", "")
    (repo / "README.md").write_text(text.replace("[![tests]", "[tests]"))
    (repo / "docs/bench.csv").unlink()
    commit(repo, "Trim documentation")
    assert lost(repo, capsys) == ["docs/overview.webp", "docs/demo.mp4", "docs/run.mp4", "Benchmarks", "docs/bench.csv"]


def test_replacements_moves_and_renames_pass(repo, capsys):
    text = BASE.replace("docs/scaling.png", "docs/scaling_gpu.webp").replace("## Install", "### Install")
    text = text.replace("![Overview](docs/overview.webp)\n", "").replace("## Results\n", "## Results\n\n![Overview](docs/overview.webp)\n")
    (repo / "README.md").write_text(text.replace("docs/scaling.py", "benchmarks/scaling.py"))
    (repo / "docs/scaling.png").rename(repo / "docs/scaling_gpu.webp")
    (repo / "benchmarks").mkdir()
    (repo / "docs/scaling.py").rename(repo / "benchmarks/scaling.py")
    commit(repo, "Move scaling material")
    assert lost(repo, capsys) == []


def test_replacement_counts_per_section_and_stale_links_fire(repo, capsys):
    text = BASE.replace("![Scaling](docs/scaling.png)\n", "").replace("<video", "![New](docs/new.webp)\n<video")
    (repo / "README.md").write_text(text)
    (repo / "docs/scaling.py").rename(repo / "docs/timing.py")
    commit(repo, "Rework figures")
    assert lost(repo, capsys) == ["docs/scaling.png", "docs/scaling.py"]


def test_removals_listed_under_what_to_review_pass(repo, capsys):
    (repo / "README.md").write_text("# Tool\n")
    commit(repo, "Shorten the README")
    body = "## What changes\n\noverview.webp\n\n## What to review\n\nRemoves Install, Results, Benchmarks, docs/demo.mp4, scaling.png, run.mp4.\n\n## Follow-ups\n\nNone.\n"
    assert lost(repo, capsys, body) == ["docs/overview.webp"]
    assert lost(repo, capsys, body.replace("Removes", "Removes overview.webp,")) == []


@pytest.mark.parametrize("replacement", [None, "README.rst"])
def test_deleted_or_converted_readme(repo, capsys, replacement):
    (repo / "README.md").unlink()
    if replacement:
        (repo / replacement).write_text(".. image:: docs/overview.webp\n")
    commit(repo, "Replace README")
    assert len(lost(repo, capsys)) == 7 - bool(replacement)


def test_unrelated_changes_skip_the_readme(repo, capsys):
    (repo / "notes.txt").write_text("notes\n")
    commit(repo, "Add notes")
    assert lost(repo, capsys) == []
    (repo / "README.md").unlink()
    (repo / "docs/README.md").write_text("![x](x.png)\n")
    commit(repo, "Move README")
    (repo / "docs/README.md").write_text("Moved.\n")
    commit(repo, "Edit docs README")
    assert lost(repo, capsys) == ["docs/x.png"]


def test_compare_without_review_text():
    assert list(compare("README.md", "## A\n", "", set(), set(), {}, "")) == [
        (1, "The section 'A' is gone; restore or replace it, or name it under 'What to review' in the PR body")]
