# UW Plasma engineering standards

## Scope and change size

Use these standards when implementing, refactoring, testing, benchmarking, or reviewing UW Plasma work. Read the target repository's instructions and inspect its public entry points and test configuration first.

Keep lines of code and the number of touched or added files to the minimum required for a complete, readable change. Reuse repository interfaces, scientific kernels, fixtures, and configuration before adding equivalents. Keep formatting and opportunistic refactoring outside the diff. Review the final diff and explain any substantial increase in code or file count by connecting it to a requirement.

Follow the active repository's worktree, resource, compatibility, and review rules. The shared worktree policy prohibits stashing in base clones. Where worktree isolation is required, operate in your own worktree and leave the shared checkout and other contributors' changes alone. Use physics or mathematics names for concepts shared across projects. Preserve the project's declared Python and JAX support, including its compatibility handling for optional dependencies.

## JAX and SOLVAX

- Centralize solver, preconditioner, and stepper integration in SOLVAX. Use its shared entry points and put genuinely reusable improvements there. Promote a shared solver, preconditioner, or stepper primitive to SOLVAX once two real callers prove the interface. Keep repository-specific physics and discretizations in their owning code and give SOLVAX the operators and parameters they expose.
- Enforce explicit `float64` precision where the physics or conditioning requires it, and refuse silent `float32` degradation.
- Keep full simulations and complete solver workflows differentiable end to end in Python and JAX. Trace inputs through setup, solver and stepper calls, and the resulting reported physical observables. Verify the ordinary entry points with `jax.grad` for scalar objectives, `jax.jvp` for directional derivatives, and `jax.vjp` for pullbacks. Show that these derivatives reach the inputs used by gradient-based optimization and machine-learning pipelines. Keep arrays on device through the numerical path and preserve tracing, batching, and compilation behavior. Treat NumPy-only physics paths, kinking hard extrema, and untraced host control flow in differentiable paths as review findings.
- Check derivatives against analytic results, finite differences at an appropriate scale, or the adjoint identity as applicable, and add a gradient test whenever a physics or solver path changes. Include a complete solve or simulation in verification, with a representative objective and physically meaningful inputs. Cover convergence and any documented restrictions on differentiability.
- Make `device='auto'` use all verified resources across multi-core CPUs (Apple Silicon and Linux), GPUs, and multi-node topologies through the normal entry points, and verify the resolved backend.
- Scale parameter sweeps and independent ensembles across OS processes with single-thread BLAS and XLA per worker before adding intra-solve spatial sharding. When multi-device sharding is requested, use explicit placement and raise an error rather than silently falling back to a single device or `cuda:0`.
- Write distributed spectral and grid transforms with explicit `shard_map` and `all_to_all` or `ppermute`. Assemble static constants locally per process and use `donate_argnums` to avoid rank-0 memory spikes. Key persistent compilation caches by allocation, hardware, and environment, and disable the persistent cache in multi-task steps if the installed JAX version hangs on warm replay.
- Before reporting scaling, verify full-state parity in `float64` between 1 and N devices (to rounding for one step or linear solve, and a stated, measured tolerance for long nonlinear runs), end-to-end AD (`grad`, `jvp`, `vjp`) parity against finite differences, and consistency across available CPU, GPU, and multi-node runs with the same input, dtype, and tolerance. Report any CPU, GPU, or multi-node path that could not be run.
- Prioritize matrix-free operator actions, structured algorithms, memory efficiency, and high-order discretizations and integrators suited to the problem. Measure accuracy and convergence against the expected order when it applies. Use Pallas for kernels that benefit from it on supported hardware. Provide a supported JAX fallback for devices that lack the selected Pallas kernel. Keep normal automatic fallback quiet, verify the mathematical contract across paths, and measure speedups and accuracy on the target backend.

## Scientific verification and CI

Require at least 95% measured test coverage (line and branch coverage where practical) of the physics, numerics, mathematics, and algorithmic implementation. Identify the in-scope modules or implementation lines and report the denominator, revision, and metric alongside the test command. Report any exclusions and their rationale. Review coverage across all four areas so incidental execution or broad package averages cannot substitute for exercise of the scientific implementation.

Make literature review a core part of scientific design and verification. Ground physical models, numerical algorithms, tolerances, and edge cases in published papers, textbooks, and independent reference codes. Verify cited numbers, equations, and DOIs directly against primary paper bodies; never guess paywalled values, and mark unverified references explicitly. Identify the applicable equation, theorem, figure, table, or algorithm and give its assumptions, the expected observable, and the basis for the tolerance. Translate the references into reproducible tests with the input, revision, dtype, backend, and command. Choose evidence such as a manufactured solution, analytic limit, invariant, convergence rate, or published benchmark, and assert the expected mathematical or physical result.

Cross-check applicable results with established independent codes. Candidate references include DESC, VMEC++, SIMPLE, FIRM3D, SIMSOPT, MONKES, YANCC, SFINCS, GX, stella, GS2, Hermes-3, FreeMHD, and AGNI. Choose the code that implements the relevant equations. Record its version and any alignment of geometry, normalization, discretization, and boundary conditions needed for the comparison. Document the origin and explicit redistribution permission or license for every bundled reference table or dataset.

Keep CI fast and deliberate by using the smallest cases that exercise the relevant invariants and failure modes. Collect coverage in the main test run instead of duplicating the same suite across separate test and coverage PR jobs, cache fetched reference data and build artifacts, and reuse compilation and fixtures where practical. Move long sweeps, multi-hour compatibility matrices, large benchmark runs, and hardware-specific experiments to `main` or scheduled runs when the small PR checks enforce the same contract. Verify test discovery so `--ignore-glob` or filter patterns never silently drop test files. Record actual wall time and any coverage or validation left to an explicit hardware or benchmark run.

## Examples, routine output, and artifacts

- For library packages, put the editable inputs directly in each standalone Python example. For projects with a TOML-deck interface, pair the example with a real CLI input and verify both entry points with the same representative inputs. Keep settings helpers and `if __package__` import branches out of the examples. Keep Python scripts flat and runnable from top to bottom, with briefly explained user-editable parameters near the top and progress emitted through plain `print(...)`.
- Keep `def main`, a `__main__` guard, `argparse`, `sys.argv`, and `flush=True` out of example scripts. Put shared implementation in the library if an example would otherwise grow its own infrastructure.
- Make documented runs quiet for beginners. Routine execution must emit zero `RuntimeWarning` or `UserWarning` messages, including warning tracebacks. Check normal example and CLI commands with their default inputs. Fix the warning source or handle a specifically understood condition where it occurs. Preserve actionable errors.
- Compress all tracked figures and movies as WebP, optimized PNG, or compressed MP4 or WebM (keep raw `.bmp`, `.tiff`, `.gif`, and oversized uncompressed PNGs out of version control) to keep repository footprints small. Every tracked image and data file is used by the docs, code, tests or build configuration; remove the rest. Confirm that compression preserves readability at the displayed size.
- Update documentation, tutorials, and API or I/O pages in the same PR as physics, solver, sharding, API, or I/O changes so docs never lag behind the code. Present governing physics, equations, models, algorithms, primary-source citations, worked tutorials, and explicit inputs and outputs in concise, plain prose (`skills/plain-prose/SKILL.md`), with no filler or unresolved placeholder tokens.
- Write each README for users and make it visual. Open with a top visual, give an install line, and follow with a first example to paste. For physics and solver codes, summarize features alongside measured scaling, parallelization, sharding, CPU-vs-GPU, and multi-node HPC behavior: cite only verified paired timings with input size and hardware, and state plainly when single-device execution or ensembles-first runs beat spatial sharding. Show evidence as figures or movies, compressed as WebP, PNG or MP4, and keep the text concise. No README figure, movie or section is removed without the maintainer's review and an independent evaluation. Replace or add instead. With a base revision the checker reports each README figure, movie, level-two or level-three heading, and linked file that the change takes away. A new figure or movie in the same section counts as a replacement. A removal passes once the PR body names the item under `What to review`.
- Tracked files describe the present state. Leave out history, PR and issue numbers used as history, changelog files, and provenance notes added only to satisfy a check.
- Keep `.ipynb` files and stray datasets, benchmark outputs, logs, checkpoints, and plot dumps out of version control. Check the tracked diff and untracked files after running examples or benchmarks.

## Commits and pull requests

Use your own human contributor name and email in Git. Check the effective identity before committing and verify the resulting commit. Preserve other contributors' work and authorship, including when carrying existing commits to another branch.

Use exactly these six level-two Markdown headings in the PR body, in order.

1. **Context** explains the problem and why this change matters.
2. **What changes** describes what people will observe or what the implementation now does.
3. **Timings, Performance & Accuracy** gives measured timings and scientific results with enough context to reproduce them. State which measurements remain pending or do not apply.
4. **Pros & Cons** explains the material tradeoffs.
5. **What to review** focuses reviewers on decisions, assumptions, or evidence that deserve attention.
6. **Follow-ups** names remaining work if any.

Use specific, attribution-neutral human prose in tracked text and public communications, including commit messages, PRs, issues, and comments. Discuss the work, its behavior, and its evidence. Omit credit lines about how the text was produced, repetitive stock summaries, em dashes, emojis, and leaked absolute machine paths. Preserve genuine human authorship. Pass body text via `--body-file` when creating or editing a PR or issue. One exception applies to workflow files: the pattern of a CI step that reads commit messages and fails the job when it finds an assistant trailer may name the tools it rejects, because a guard that forbids a term has to name it. Comments, step names, echo text and every other file stay subject to the rule.

Write public text the way a colleague talks: short, plain and conversational, in the first person, with everyday words. See `skills/plain-prose/SKILL.md`.

Keep these words and phrases out of public prose, including their inflections where applicable. `delve`, `leverage`, `utilize`, `robust`, `cutting-edge`, `seamless`, `powerful`, `comprehensive`, `it's worth noting`, `in order to`, `state-of-the-art`, `best-in-class`, `production-ready`, `flagship`, `headline`, `first-class`, `demonstrably`, `pivotal`, `ecosystem`, `landscape`, `streamline`, `holistic`, `synergy`, `moreover`, `furthermore`, and `additionally`. Omit exclamation marks, stock contrast constructions such as `not just X, it’s Y`, and gerund tails such as `ensuring` and `highlighting`. Review commit messages and public documentation for the same prose and attribution requirements.

Fix the root cause. Leave tests unskipped, keep tolerances as tight as the method supports, and put a fix for an upstream bug upstream instead of working around it downstream.

Each repository uses one merge method. Use the repository's method. Retarget stacked pull requests to the new base before deleting a parent branch.

Require explicit owner approval in the prompt before running `gh pr merge`, tagging a release, deleting repository data, or editing another contributor's PR description. Repository access, a passing check, and a review approval each leave this prompt requirement in effect.

## Independent verification and evidence

Give the independent verifier the same revision, evidence, and applicable requirements. Record the full Git revision and distinct, nonblank author and verifier identifiers in the evidence record. Review citations, rerun material checks, and record each finding with its location or reproduction and its outcome. Mark unavailable checks and pending verification explicitly.

Distinguish repeatable facts from judgments. File presence, literal patterns, command exit status, the coverage calculation, and recorded Git metadata can be checked directly. Minimality, scientific evidence, prose clarity, and the suitability of a numerical method need independent verification. Use style findings as leads for inspection. Verify authorship in Git and check owner approval against the prompt.

For performance and accuracy claims, record the revision, command, input and size, software versions, hardware and topology, dtype, and relevant settings. When timing JAX, separate compile, setup, host-device transfer, warm steady-state step, and end-to-end wall times, synchronize pending device work, and state the repetitions and statistic used. Compare the baseline and change under the same conditions, report peak memory when relevant, and give the reference value, error metric, and tolerance used for accuracy.
