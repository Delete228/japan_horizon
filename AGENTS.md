# Japan Horizon

The public project is japan_horizon. The local checkout may have a different spelling.
Read PLAN.md for milestones, CONCEPT.md for play intent and the relevant sections of ARCHITECTURE.md for constraints. Update all affected contracts when changing a rule.

## Work together

- Agree on the owner of each change and its shared interfaces before parallel edits. Keep unrelated changes intact. One integrator owns the workspace manifests, lockfile and final checks.
- Keep commits reviewable. Report changed files, commands actually run, platforms actually tested and remaining risks. Preserve authorship and GPL-3.0-only for code.
- Never commit keys, local paths, signing files, APKs, build caches, user records, or imported geodata. Establish provenance and licence before adding third-party content.
- Do not publish changes, change shared history or add CI without the maintainer's request.

## Design

- model contains platform-independent values and the temporary 0.0 driving probe. The first real physics model belongs in simulation. Keep wgpu, window events, OS handles and wall clock out of simulation.
- Client adapters normalize input and own platform lifetimes. Drop Android surfaces before the native window is released. Reset continuous inputs on lost focus.
- Presentation consumes immutable state. Gameplay progression must never depend on rendering, camera or network timing.
- Keep road connectivity, driving surfaces and visual detail consistent. World compilation is reproducible. Multiplayer does not require identical physics on every device.
- Only add crates when they have a real user. Avoid unrelated framework migrations or speculative services.

## Verification

Use the commands in README.md. Run formatting, workspace tests and Clippy before handing off. For rendering or platform changes verify a real frame on macOS ARM64 and AYN Thor when available. Check controller axes, pause/resume and frame times; explicitly flag untested paths. Keep the universal APK compatible with all four Android ABIs and the Windows x64 target. Never infer a successful launch from compilation alone.
