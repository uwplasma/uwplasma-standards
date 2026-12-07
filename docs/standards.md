# UW Plasma engineering standards

## Scope and change size

Use these standards when implementing, refactoring, testing, benchmarking, or reviewing UW Plasma work. Read the target repository's instructions and inspect its public entry points and test configuration first.

Keep lines of code and the number of touched or added files to the minimum required for a complete, readable change. Reuse repository interfaces, scientific kernels, fixtures, and configuration before adding equivalents. Keep formatting and opportunistic refactoring outside the diff. Review the final diff and explain any substantial increase in code or file count by connecting it to a requirement.

Follow the active repository's or harness's worktree, resource, compatibility, and reviewer rules. The shared worktree policy prohibits stashing in base clones. HARTMAX requires Tyler Brandes to review each PR before merge. Where worktree isolation is required, operate in your own worktree and leave the shared checkout and contributors' changes alone. Use physics or mathematics names for concepts shared across projects. Preserve the project's declared Python and JAX support, including its compatibility handling for optional dependencies.

## JAX and SOLVAX

- Centralize solver, preconditioner, and stepper integration in SOLVAX. Use its shared entry points and put genuinely reusable improvements there. Keep repository-specific physics and discretizations in their owning code and give SOLVAX the operators and parameters they expose.
- Keep operators, time steps, and solve paths in JAX end to end. Verify forward- and reverse-mode differentiation with `jax.jvp` and `jax.vjp` across the actual entry points in scope. Keep arrays on device through the numerical path and preserve tracing, batching, and compilation behavior. Check derivatives against analytic results, a finite-difference check at an appropriate scale, or the adjoint identity as applicable.
- Make `device='auto'` work through the normal entry points and verify the resolved backend. Support multi-core CPU and GPU execution, and account for sharding and communication when the path runs across nodes. Check consistency with the same input, dtype, and tolerance where hardware is available. Report any CPU, GPU, or multi-node path that could not be run.
- Use matrix-free operator actions and high-order discretizations and integrators suited to the problem. Measure accuracy and convergence against the expected order when it applies. Use Pallas for kernels that benefit from it on supported hardware. Provide a supported JAX fallback for devices that lack the selected Pallas kernel. Keep normal automatic fallback quiet, verify the mathematical contract across paths, and measure speedups and accuracy on the target backend.

## Scientific verification and CI

Require at least 95% measured test coverage of the physics, numerics, mathematics, and algorithmic implementation. Identify the in-scope modules or implementation lines and report the denominator, revision, and metric alongside the test command. Report any exclusions and their rationale. Review coverage across all four areas so incidental execution or broad package averages cannot substitute for exercise of the scientific implementation.

Trace each material scientific change to a paper, textbook, or published benchmark. Give the relevant equation, theorem, table, figure, or algorithm identifier, its assumptions, the expected observable, and a justified tolerance. Make the result reproducible with the input, revision, dtype, backend, and test command. Choose evidence appropriate to the change, such as a manufactured solution, analytic limit, invariant, convergence rate, published result, or reference implementation. Pair executing the source lines with assertions on the mathematical or physical result.

Cross-check applicable results with established independent codes. Candidate references include DESC, VMEC++, SIMPLE, FIRM3D, SIMSOPT, MONKES, YANCC, SFINCS, GX, stella, GS2, Hermes-3, FreeMHD, and AGNI. Choose the code that implements the relevant equations. Record its version and any alignment of geometry, normalization, discretization, and boundary conditions needed for the comparison.

Keep CI fast by using the smallest cases that exercise the relevant invariants and failure modes. Reuse compilation and fixtures where practical. Keep long sweeps, large benchmark runs, and hardware-specific experiments out of routine jobs when the small checks can enforce the same contract. Record actual wall time and any coverage or validation left to an explicit hardware or benchmark run.

## Examples, routine output, and artifacts

- Pair each example workflow with a CLI `.toml` configuration and a standalone Python script. Use the same representative inputs in both and verify each entry point. Keep Python scripts flat and runnable from top to bottom, with briefly explained user-editable parameters near the top and progress emitted through plain `print(...)`.
- Keep `def main`, a `__main__` guard, `argparse`, `sys.argv`, and `flush=True` out of example scripts. Put shared implementation in the library if an example would otherwise grow its own infrastructure.
- Make documented runs quiet for beginners. Routine execution must emit zero `RuntimeWarning` or `UserWarning` messages, including warning tracebacks. Check normal example and CLI commands with their default inputs. Fix the warning source or handle a specifically understood condition where it occurs. Preserve actionable errors.
- Commit intentional documentation figures as compressed WebP or PNG. Keep the generation command or script, source inputs or citation, and meaningful rendering settings discoverable from the figure or its documentation. Confirm that compression preserves readability at the displayed size and apply any required cross-tool visual review.
- Keep `.ipynb` files and stray datasets, benchmark outputs, logs, checkpoints, and plot dumps out of version control. Check the tracked diff and untracked files after running examples or benchmarks.

## Commits and pull requests

Author commits as Rogerio Jorge, using the repository's configured address for that identity. Check the effective author before committing and verify the resulting commit. Preserve the work and authorship of other contributors.

Use exactly these six level-two Markdown headings in the PR body, in order.

1. **Context** explains the problem and why this change matters.
2. **What changes** describes what people will observe or what the implementation now does.
3. **Timings, Performance & Accuracy** gives measured timings and scientific results with enough context to reproduce them. State which measurements remain pending or do not apply.
4. **Pros & Cons** explains the material tradeoffs.
5. **What to review** focuses reviewers on decisions, assumptions, or evidence that deserve attention.
6. **Follow-ups** names remaining work if any.

Write the body in specific, human prose. Keep out AI boilerplate, repetitive stock summaries, em dashes, emojis, generated-by or co-author trailers, and leaked absolute machine paths. Refer to public behavior, symbols, and scientific concepts. Pass body text via `--body-file` when creating or editing a PR or issue.

Keep these words and phrases out of public prose, including their inflections where applicable. `delve`, `leverage`, `utilize`, `robust`, `cutting-edge`, `seamless`, `powerful`, `comprehensive`, `it's worth noting`, `in order to`, `state-of-the-art`, `best-in-class`, `production-ready`, `flagship`, `headline`, `first-class`, `demonstrably`, `pivotal`, `ecosystem`, `landscape`, `streamline`, `holistic`, `synergy`, `moreover`, `furthermore`, and `additionally`. Omit exclamation marks, stock contrast constructions such as `not just X, it’s Y`, and gerund tails such as `ensuring` and `highlighting`. Review commit messages and public documentation for the same prose and attribution requirements.

Require explicit owner approval in the prompt before running `gh pr merge`, tagging a release, deleting repository data, or editing another contributor's PR description. Repository access, a passing check, and a review approval each leave this prompt requirement in effect.

## Cross-model review and evidence

Run cross-model review on the current diff and its verification evidence using the following matrix.

| Review role | Models or profiles | Reasoning |
| --- | --- | --- |
| Primary | `opus-5-5`, `sol-6-2`, or `neon` | Medium, with low-reasoning subagents |
| Coordinator for difficult work | `fable-5-2`, `astra-6-2`, or `carbon` | Low |

Give reviewers the same revision and applicable requirements. Use a different model family for independent review. Where the active harness specifies Claude for Codex work and Codex for Claude work, follow that routing. Ask reviewers to identify concrete scientific, backend, CI, UX, or submission risks with a location or reproduction. Check findings against the source and use targeted verification to resolve material disagreements. Record the requested and actual model and reasoning settings, reviewed revision, findings, disposition, and any unavailable run. Keep unavailable or unverified review settings visible.

The supported cross-family fallback profiles are `sonnet-5-5` and `sol-6-2` at medium reasoning. Use the configured reviewer fallback when the preferred profile is unavailable. Record the substitution and its actual settings. If no supported alternative can provide independent review, report the review as pending.

Distinguish repeatable facts from judgments. File presence, literal patterns, command exit status, the coverage calculation, and the recorded author can be verified directly. Minimality, the quality of literature or scientific evidence, clarity of prose, and suitability of a numerical method need human or model review. Style checks can flag suspicious text for inspection. They cannot establish authorship from prose or demonstrate that the owner approved an operation. Check approval against the prompt.

For performance and accuracy claims, record the revision, command, input and size, software versions, hardware and topology, dtype, and relevant settings. When timing JAX, distinguish cold compilation from warm steady-state execution, synchronize pending device work, and state the repetitions and statistic used. Compare the baseline and change under the same conditions, report peak memory when relevant, and give the reference value, error metric, and tolerance used for accuracy.
