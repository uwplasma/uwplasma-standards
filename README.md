# UWPlasma standards

This repository contains the [engineering standards](docs/standards.md), the [agent skill](skills/uwplasma-standards/SKILL.md), and an offline checker for Git repositories. The [source inventory](docs/source-audit.md) lists existing project checks and the revisions examined.

## Run locally

Install with Python 3.11 or later and Git available on PATH. The checker has no third-party runtime dependencies.

```sh
python -m pip install .
uwplasma-check path/to/repo
uwplasma-check path/to/repo --base origin/main --head HEAD --pr-body body.md
uwplasma-check path/to/repo --require-evidence --coverage coverage.xml --review review.json
```

The default input is the committed tree at HEAD. A base selects changed regular files since the merge base, each commit message in the range, and repository context for data references. The scan also rechecks surviving data and images referenced in changed or deleted files at the merge base. Findings apply to whole changed files. Edits in the working tree enter the scan once committed. The checker reads Git objects without importing the target project or following its symlinks. Exit codes are 0 for clean, 1 for findings and 2 for incomplete scans or invalid inputs. Use `--json` for machine-readable findings. On a single-author branch, `--base origin/main --author "Rogerio Jorge"` also checks each commit author.

## Use the Action

Check out the target with full history, or fetch both revisions and their merge base. Use the pull_request event for a PR scan. Add a step for `uwplasma/uwplasma-standards` pinned to the reviewed 40-character commit ID. A pull request supplies the base, head and body automatically. On other events the default is a snapshot of HEAD. Use the `repository`, `base`, and `head` inputs to override the target. The action requires Python 3.11 or newer on the runner.

```yaml
permissions:
  contents: read
steps:
  - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4
    with:
      fetch-depth: 0
  - uses: uwplasma/uwplasma-standards@REVIEWED_COMMIT_SHA
```

## What a clean scan establishes

Projects with a tracked file size budget can enforce it with `--max-blob-bytes N`. The static checks cover public prose patterns, PR sections, example structure, device defaults, selected warning patterns and repository artifacts. The CLI looks for example decks by name, data references by literal filename, and PNG/WebP source or generation notes in tracked text. Computed paths, shared decks, compression quality, and provenance quality need review. A small PR can be checked without running physics simulations. Full-tree time depends on the number and size of tracked files.

For a scientific gate, pass `require-evidence: 'true'` and paths for both `coverage` and `review`. Generate Cobertura XML from tests on the reviewed head with the scientific modules included. The checker verifies at least 95% of reported executable lines. CI must provide a trusted report and verify the chosen denominator. A line count alone cannot establish physical accuracy.

The review JSON records the exact Git commit, the primary and independent coordinator profiles, and the evidence below. Use one entry per topic in `physics`, `numerics`, `mathematics`, `algorithm`, `solvax`, `jvp`, `vjp`, `device`, `performance`, and `repository-size`. For a passing entry, give a tracked evidence path, a reference such as the paper and equation, and the measured result. Scientific and derivative topics require a test, benchmark, validation or verification path. Supply at least ten characters of detail per result, reference or inapplicability reason. Changes beyond documentation require at least one applicable result. For an inapplicable topic give a specific reason. The checker verifies record structure and revision. Independent review verifies the claims, backend runs, timing method, literature and scope. Generate this record outside the target commit to avoid a self-referential revision.

```json
{
  "revision": "<full checked commit>",
  "primary": {"model": "sol-6-2", "effort": "medium"},
  "reviewer": {"model": "fable-5-2", "effort": "low"},
  "evidence": {
    "physics": {"status": "pass", "path": "tests/test_equilibrium.py", "reference": "<paper and equation>", "result": "<error, tolerance and command>"},
    "solvax": {"status": "inapplicable", "reason": "<why this change has no solver integration>"}
  }
}
```

The fragment illustrates two topics. Supply all ten for validation. Keep owner approvals and reviewer identities in the normal review system. The checker neither launches paid model sessions nor authenticates a submitted review.

## Develop

```sh
python -m pip install -e '.[test]'
python -m coverage run -m pytest -q
python -m coverage report
```

CI enforces 95% statement coverage of the checker itself. Install the agent skill by linking its directory into the skill directory of the chosen client. Keep the repository accessible so the skill can open the detailed standards.
