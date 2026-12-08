---
name: uwplasma-standards
description: Apply UW Plasma engineering and submission standards when writing, refactoring, testing, benchmarking, or reviewing code and pull requests in UW Plasma repositories.
---

# UW Plasma standards

Read the [standards](../../docs/standards.md) in this repository before editing. Check the target repository's instructions, existing entry points, and conventions. Carry the applicable requirements through implementation, verification, and submission.

- Keep the diff and file count as small as the complete change allows. Reuse established interfaces and shared code. Route solver, preconditioner, and stepper integration through SOLVAX.
- Keep full simulations and complete solver workflows differentiable in JAX end to end. Verify `jax.grad`, `jax.jvp`, and `jax.vjp` through the ordinary entry points into gradient-based optimization and machine-learning pipelines. Verify `device='auto'` and account for multi-core CPUs, GPUs, and multi-node execution. Use matrix-free high-order operators and Pallas where appropriate, with backend and performance evidence.
- Ground physical models, algorithms, tolerances, and edge cases in published papers, textbooks, and independent reference codes. Require at least 95% coverage of the physics, numerics, mathematics, and algorithms in scope. Report the coverage denominator and verification limits. Keep CI fast.
- Write flat, self-contained Python examples with top-of-file parameters and plain `print` progress. Pair them with actual CLI inputs when the project uses TOML decks. Keep settings helpers and package-dependent imports out of examples. Keep routine runs free of `RuntimeWarning` and `UserWarning` output. Store intentional figures as compressed WebP or PNG, and keep only images and data files that the repository uses. Keep notebooks and stray outputs out of the tree. Make READMEs visual and user-facing, and remove no README figure, movie or section without maintainer review and independent evaluation. Describe the present state in tracked files, with no history, changelogs or provenance notes.
- Fix root causes: no skipped tests, no loosened tolerances, no downstream workaround for an upstream bug.
- Use the prescribed six PR headings, short conversational prose (see `skills/plain-prose/SKILL.md`), and measured evidence. Pass PR and issue bodies with `--body-file`. Use your own Git identity and preserve other contributors' authorship. Record the reviewed revision and distinct author and verifier identifiers. Use the repository's merge method, and retarget stacked pull requests before deleting a parent branch.
- Run `gh pr merge`, tag a release, delete repository data, or edit another contributor's PR description only with explicit owner approval in the prompt.

Use local checks and review to verify what can be established from the diff. Record reproducible results for scientific validity, runtime, portability, and approvals. Treat automated style findings as leads for review.
