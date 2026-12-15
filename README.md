# UWPlasma standards

This repository contains the [engineering standards](docs/standards.md), the [reusable skill](skills/uwplasma-standards/SKILL.md), and an offline checker for Git repositories. The [plain-prose skill](skills/plain-prose/SKILL.md) guides public writing. The [source inventory](docs/source-audit.md) lists existing project checks and the revisions examined.

## Scientific requirements

Start with a literature review. Use published papers, textbooks, and independent reference codes to justify physical models, numerical algorithms, tolerances, and edge cases. Record the equation or benchmark and the expected observable in the tests.

Full simulations and complete solver workflows must be differentiable end to end in JAX so they compose directly into gradient-based optimization and machine-learning pipelines. Test `jax.grad`, `jax.jvp`, and `jax.vjp` from physical inputs through the solve or time integration to the final objective or diagnostic. Compare derivatives against an analytic result or an independently verified numerical reference.

## Run locally

Install with Python 3.11 or later and Git available on PATH. The checker has no third-party runtime dependencies.

```sh
python -m pip install .
uwplasma-check path/to/repo
uwplasma-check path/to/repo --base origin/main --head HEAD --pr-body body.md --comment first.md --comment second.md
uwplasma-check path/to/repo --require-evidence --coverage coverage.xml --review review.json
```

The default input is the committed tree at HEAD. A base selects changed regular files since the merge base, each commit message in the range, and repository context for data references. The scan also rechecks surviving data and images referenced in changed or deleted files at the merge base. Findings apply to whole changed files. Edits in the working tree enter the scan once committed. The checker reads Git objects without importing the target project or following its symlinks. Exit codes are 0 for clean, 1 for findings and 2 for incomplete scans or invalid inputs. Use `--json` for machine-readable findings.

Repeat `--comment FILE` to check Markdown drafts of PR, issue, or review comments for attribution and prose. The six PR headings apply to `--pr-body FILE`. Use your own human contributor name and email when committing, and preserve other contributors' authorship.

On a single-author branch, pass `--author` with the expected human Git name and `--base` with the base ref to validate the selected commits.

## Use the Action

Check out the target with full history, or fetch both revisions and their merge base. Add a step for `uwplasma/uwplasma-standards` pinned to the reviewed 40-character commit ID. On `pull_request`, the action uses the base and head revisions and checks the PR title and body. Review events that include a pull request also supply its revisions. Events without a pull request object default to a snapshot of HEAD. Use the `repository`, `base`, and `head` inputs to override the target. The action requires Python 3.11 or newer on the runner.

The optional `comment` input reads a local file with public comment text. Workflows that subscribe to `issue_comment`, `pull_request_review_comment`, or `pull_request_review` also check the incoming comment or review body. A workflow subscribed only to `pull_request` runs when that event fires. Add the relevant event subscriptions to check discussion and reviews.

```yaml
permissions:
  contents: read
steps:
  - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4
    with:
      fetch-depth: 0
      persist-credentials: false
  - uses: uwplasma/uwplasma-standards@REVIEWED_COMMIT_SHA
```

## What a clean scan establishes

Projects with a tracked file size budget can enforce it with `--max-blob-bytes N`. The static checks cover public prose patterns, PR sections, README figures and sections in a diff, example structure, device defaults, selected warning patterns, unresolved placeholder tokens, oversized raster images and repository artifacts. PAIR activates when the scanned revision tracks an input TOML under an `examples/` directory, or when the root README shows a declared project command running a tracked TOML input elsewhere. Packaging and lint configuration do not activate it. In a library without example decks, put editable values at the top of each Python script. `example-late-parameter` flags an upper-case literal assigned after the first run step of an example. Setup before it is not a run step: imports, including `try` blocks that only import and whose handlers import, assign constants, pass or raise; assignments built from literals and earlier parameters through NumPy and `jax.numpy` array builders, `dict`, `list`, `tuple`, `set`, `range`, scalar casts, `Path` and `os.path` joins, clock reads and environment variable reads; `os.environ` assignments and `setdefault`; `matplotlib.use`, `rcParams.update` and `jax.config.update`; and `print` of a banner built from those values, `jax.devices()`, `jax.device_count()`, `jax.default_backend()` or a module `__version__`. A call into the project or another package, a file read or write, or any other constructor starts the run. The checker flags example-local `_settings.py` helpers and `if __package__` wrappers even when a matching deck exists. The CLI looks for example decks by name. A tracked image or data file passes when the repository uses it: tracked text names its path or file name, a glob with a directory or name prefix matches it (for example package data `geom/*.npz`), or a Python loader in the same package formats a name such as `f"{STEM}{suffix}.npz"` from a string that begins the file name and ends at `_` or `-`. A file that nothing uses gets MEDIA or DATA. Fully computed paths, shared decks and compression quality need review. A `SOURCES.md` file in a skill folder is a bibliography, so its linked and bold source titles and its URLs are exempt from the attribution term check. A small PR can be checked without running physics simulations. Full-tree time depends on the number and size of tracked files.

For a scientific gate, pass `require-evidence: 'true'` and paths for both `coverage` and `review`. Generate Cobertura XML from tests on the reviewed head with the scientific modules included. The checker verifies at least 95% of reported executable lines. CI must provide a trusted report and verify the chosen denominator. A line count alone cannot establish physical accuracy.

The review JSON records the full Git commit as `revision` and distinct, nonblank `author` and `verifier` identifiers. Include evidence for `physics`, `numerics`, `mathematics`, `algorithm`, `solvax`, `grad`, `jvp`, `vjp`, `simulation`, `literature`, `device`, `performance`, and `repository-size`. For a passing entry, give a tracked evidence path, a reference such as the paper and equation, and the measured result. Physics, numerics, mathematics, algorithms, derivatives, and complete simulations require a test, benchmark, validation, or verification path. The `grad` and `simulation` paths must point to runnable source files. Supply at least ten characters of detail per result, reference or inapplicability reason. Changes beyond documentation require at least one applicable result. For an inapplicable topic give a specific reason. Generate this record outside the target commit so it can identify the reviewed revision.

- For `grad`, give the inputs, scalar objective, derivative reference, and error tolerance for a full workflow.
- For `simulation`, give the run command, device, solver or stepper, and measured observables with tolerances for a complete run.
- For `literature`, connect the relevant papers, books, or independent codes to the physical assumptions, numerical choices, tolerances, and edge cases under review.

```json
{
  "revision": "<full checked commit>",
  "author": "<author identifier>",
  "verifier": "<independent verifier identifier>",
  "evidence": {
    "physics": {"status": "pass", "path": "tests/test_equilibrium.py", "reference": "<paper and equation>", "result": "<error, tolerance and command>"},
    "solvax": {"status": "inapplicable", "reason": "<why this change has no solver integration>"}
  }
}
```

The fragment illustrates two topics. Supply all 13 for validation. The checker verifies record structure and revision. The independent verifier checks the claims, backend runs, timing method, literature, and scope. Keep owner approvals in the normal review system.

## Develop

```sh
python -m pip install -e '.[test]'
python -m coverage run -m pytest -q
python -m coverage report
```

CI runs a full-tree scan of this repository and enforces 99% statement coverage of the checker package. The scientific coverage floor for reviewed projects is 95%. Install the skill by linking its directory into the skill directory of the chosen client. Keep the repository accessible so the skill can open the detailed standards.
