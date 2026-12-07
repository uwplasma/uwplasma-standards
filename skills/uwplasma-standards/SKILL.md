---
name: uwplasma-standards
description: Apply UW Plasma engineering and submission standards when writing, refactoring, testing, benchmarking, or reviewing code and pull requests in UW Plasma repositories.
---

# UW Plasma standards

Read the [standards](../../docs/standards.md) in this repository before editing. Check the target repository's instructions, existing entry points, and conventions. Carry the applicable requirements through implementation, verification, and submission.

- Keep the diff and file count as small as the complete change allows. Reuse established interfaces and shared code. Route solver, preconditioner, and stepper integration through SOLVAX.
- Keep the numerical path in JAX end to end. Verify applicable `jax.jvp` and `jax.vjp` behavior and `device='auto'` dispatch. Account for multi-core CPUs, GPUs, and multi-node execution. Use matrix-free high-order operators and Pallas where appropriate, with backend and performance evidence.
- Require at least 95% coverage of the physics, numerics, mathematics, and algorithms in scope. Anchor scientific assertions to literature and report the coverage denominator and verification limits. Keep CI fast.
- Pair beginner-facing examples with a CLI `.toml` and a flat Python script with top-of-file parameters and plain `print` progress. Keep routine runs free of `RuntimeWarning` and `UserWarning` output. Store intentional figures as compressed WebP or PNG with provenance. Keep notebooks and stray outputs out of the tree.
- Use the prescribed six PR headings, human prose, and measured evidence. Pass PR and issue bodies with `--body-file` and author commits as Rogerio Jorge. Use the documented cross-model review matrix and record what actually ran.
- Run `gh pr merge`, tag a release, delete repository data, or edit another contributor's PR description only with explicit owner approval in the prompt.

Use local checks and review to verify what can be established from the diff. Record reproducible results for scientific validity, runtime, portability, and approvals. Treat automated style findings as leads for review.
