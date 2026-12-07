import json
import subprocess

import pytest

from uwplasma_check.cli import main
from uwplasma_check.evidence import SCIENTIFIC, coverage_result, review_result


def git(root, *args):
    return subprocess.check_output(["git", "-C", root, *args], text=True).strip()


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Tester")
    git(tmp_path, "config", "user.email", "tester@example.org")
    (tmp_path / "doc.md").write_text("Read fixture.csv. Plot provenance is chart.png.\n")
    for name in ["fixture.csv", "chart.png", "old.csv", "bad.ipynb"]:
        (tmp_path / name).write_text("")
    git(tmp_path, "add", ".")
    git(tmp_path, "-c", "commit.gpgsign=false", "commit", "-qm", "Add reference")
    return tmp_path


def test_scan(repo, capsys):
    assert main([str(repo), "--json"]) == 1
    rows = json.loads(capsys.readouterr().out)
    assert {r["path"] for r in rows} == {"old.csv", "bad.ipynb"}
    (repo / "examples").mkdir()
    (repo / "examples/run.py").write_text("print('running')\n")
    git(repo, "add", "examples")
    git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "Leverage sample")
    assert main([str(repo), "--base", "HEAD~1"]) == 1
    out = capsys.readouterr().out
    assert "PAIR" in out and "old.csv" not in out
    assert main([str(repo), "--base", "HEAD"]) == 0
    assert main([str(repo), "--base", "missing"]) == 2


@pytest.mark.parametrize("remove_document", [False, True])
@pytest.mark.parametrize("keep_other_reference", [False, True])
def test_diff_rechecks_assets_referenced_in_changed_documents(
    repo, capsys, remove_document, keep_other_reference
):
    if keep_other_reference:
        (repo / "other.md").write_text("Read fixture.csv. Chart source is chart.png.\n")
        git(repo, "add", "other.md")
        git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "Document sources")
    doc = repo / "doc.md"
    if remove_document:
        doc.unlink()
    else:
        doc.write_text("Overview\n")
    git(repo, "add", "-A")
    git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "Update documentation")
    assert main([str(repo), "--base", "HEAD~1", "--json"]) == int(not keep_other_reference)
    rows = json.loads(capsys.readouterr().out)
    expected = set() if keep_other_reference else {("fixture.csv", "DATA"), ("chart.png", "MEDIA")}
    assert {(row["path"], row["code"]) for row in rows} == expected


def test_inputs(repo, tmp_path, capsys):
    cov = tmp_path / "coverage.xml"
    cov.write_text('<coverage lines-covered="94" lines-valid="100"/>')
    pr = tmp_path / "body"
    pr.write_text("Short body")
    assert main([str(repo), "--base", "HEAD", "--coverage", str(cov), "--pr-body", str(pr)]) == 1
    assert "E001" in capsys.readouterr().out
    cov.write_text('<coverage lines-covered="95" lines-valid="100"/>')
    assert not list(coverage_result(cov))
    cov.write_text('<coverage lines-covered="0" lines-valid="0"/>')
    assert main([str(repo), "--coverage", str(cov)]) == 2


def test_review(repo):
    head = git(repo, "rev-parse", "HEAD")
    record = {"revision": head, "primary": {"model": "sol-6-2", "effort": "medium"},
              "reviewer": {"model": "fable-5-2", "effort": "low"},
              "evidence": {t: {"status": "inapplicable", "reason": "Documentation only"}
                           for t in SCIENTIFIC}}
    record["evidence"]["physics"] = {"status": "pass", "path": "doc.md", "reference": "Eq. 1",
                                     "result": "Relative error 1e-8"}
    path = repo / "review.json"
    path.write_text(json.dumps(record))
    assert main([str(repo), "--review", str(path), "--base", "HEAD"]) == 0
    record["reviewer"]["model"] = "sol-6-2"
    record["evidence"].pop("jvp")
    path.write_text(json.dumps(record))
    assert {r[0] for r in review_result(path, "other", {"doc.md"})} == {"E002", "E003", "E004"}


def test_required_evidence(repo):
    assert main([str(repo), "--require-evidence"]) == 2


def test_commit_identity(repo, capsys):
    git(repo, "-c", "user.name=Codex", "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", "Adjust tests")
    assert main([str(repo), "--base", "HEAD~1", "--author", "Tester"]) == 1
    out = capsys.readouterr().out
    assert "AI-IDENTITY" in out and "AUTHOR" in out


def test_media_provenance_and_explicit_example_deck(repo, capsys):
    (repo / "image.webp").write_bytes(b"")
    (repo / "examples").mkdir()
    (repo / "examples" / "case.py").write_text("print('Run with settings.toml')\n")
    (repo / "examples" / "settings.toml").write_text("steps = 2\n")
    git(repo, "add", ".")
    git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "Add example and image")
    assert main([str(repo), "--base", "HEAD~1", "--json"]) == 1
    rows = json.loads(capsys.readouterr().out)
    assert [(r["path"], r["code"]) for r in rows] == [("image.webp", "MEDIA")]


def test_source_bytes_and_size_budget(repo, capsys):
    (repo / "solver.cfg").write_text("path = /" + "pscratch/user42/run\n")
    git(repo, "add", "solver.cfg")
    git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "Configure solver")
    assert main([str(repo), "--base", "HEAD~1", "--max-blob-bytes", "10", "--json"]) == 1
    assert {r["code"] for r in json.loads(capsys.readouterr().out)} == {"SIZE", "private-path"}
    assert main([str(repo), "--max-blob-bytes", "0"]) == 2
