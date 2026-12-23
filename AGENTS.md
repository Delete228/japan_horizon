# Japan Horizon

The public project is japan_horizon.
Read PLAN.md for milestones, CONCEPT.md for play intent and the relevant sections of ARCHITECTURE.md for constraints. Update all affected contracts when changing a rule.

## Language

Write in clear English for an international audience. Follow the spelling in the README across documentation, agent instructions and handoffs, code comments, UI text, tool output, tests, commit messages, pull requests, reviews and release notes. Keep API identifiers, file paths, proper names and intentional in-world lettering intact. Reply to the maintainer in their preferred language.

## Work together

- For work spanning several systems, the lead coordinates and delegates implementation to subagents. Start with the user goal, observable acceptance criteria and a small shared interface. Assign each file a single writer. Typical boundaries are physics and tests, presentation, platform adapters, and development tools. Do not delegate a second edit to an occupied file.
- Send interface changes directly to affected owners. Authors should test their part and report assumptions, edge cases and remaining risks. Keep new behavior covered by focused regressions. The lead handles integration, collects the actual diff including new files, reviews every change and reruns checks on the combined tree. Check signs, units, timing, lifecycle, failure paths, content provenance and feature isolation. Resolve findings before handoff.
- Prefer small typed APIs, explicit units and clear state ownership. Keep the fixed-step code free of I/O. Avoid per-tick allocations and unnecessary copies. Treat any performance claim as a measurement with a device and scenario.
- Agree on the owner of each change and its shared interfaces before parallel edits. Keep unrelated changes intact. One integrator owns the workspace manifests, lockfile and final checks.
- Keep commits reviewable. Report changed files, commands actually run, platforms actually tested and remaining risks. Preserve authorship and GPL-3.0-only for code.
- Never commit keys, local paths, signing files, APKs, build caches, user records, or imported geodata. Establish provenance and license before adding third-party content.
- Work on a topic branch off the latest `origin/main` (use `codex/<topic>` for agent work). Never commit or push directly to `main`. Open a pull request, review the complete diff and wait for `Rust and driving tests` before merging.
- Pull requests run headless checks. Full builds and releases require a manual Actions run. Read [docs/RELEASE.md](docs/RELEASE.md) before changing packaging. Do not trigger full builds, publish, merge, rewrite shared history or change CI without the maintainer's request.

## Design

- A request to recreate a named place closely or to work on it “like Akihabara” starts the [place review](docs/art/authoring/PLACE_REVIEW.md). The maintainer need only name the place. Include the [role prompts](docs/art/authoring/PLACE_REVIEW.md#assignment-prompts) in assignments. Use OpenStreetMap first for building outlines and approximate street axes, with World Store as a comparison aid. Roads checks lane counts and sets project widths before generation. Preserve simple outlines and review complex ones for safe simplification. Check the core and transition on the plan and from the road.

- For visual work, read [the art direction](ART_DIRECTION.md), [the design agent brief](art/AGENTS.md) and [the artist guide](ART_GUIDE.md) first. Designers and their agents can change rendering code, shaders, generators, asset formats and tooling. Treat the memory estimates as starting points for experiments. Compare the same view and drive before and after.

- model contains platform-independent values. simulation owns vehicle dynamics and the connected test track. Keep wgpu, window events, OS handles and wall clock out of simulation.
- Client adapters normalize input and own platform lifetimes. Drop Android surfaces before the native window is released. Reset continuous inputs on lost focus.
- Presentation consumes immutable state. Gameplay progression must never depend on rendering, camera or network timing.
- Keep road connectivity, driving surfaces and visual detail consistent. World compilation is reproducible. Multiplayer does not require identical physics on every device.
- Only add crates when they have a real user. Avoid unrelated framework migrations or speculative services.

For offline building generators, transport structures and authored districts, follow the [Building Studio instructions](tools/world-builder/AGENTS.md) and [map handoff](docs/art/authoring/MAP_HANDOFF.md). Keep work on the map producer and the asset kit in their assigned worktrees.

## Shared devices and agent control

- Read docs/DEBUG.md before operating the game. Prefer headless tests first. Use the opt-in debug build for live automated tests on Mac or AYN Thor. Never assume a running game is free for input.
- Use agent_claim before changing the session or injecting any input. A debug startup claim lasts 15 seconds. Refresh it explicitly before the deadline while working. Use agent_status for observation. Verify the visible “AI AGENT IN CONTROL” badge. Keep the claim active while testing. Pause testing if ownership expires or the user takes over. Never drive by keyboard, touch or ADB around this guard.
- Always call agent_release in a cleanup path, restore normal play, verify the badge has gone and remove only ADB forwards you created. The timeout is a fallback for disconnects. Tell the user which device is ready to play.
- Keep test tokens, recordings, local tools and debug builds private. Ship without debug-api, its listening socket or the Android network permission.

## Verification

Use the commands in README.md. Run formatting, workspace tests and Clippy before handing off. For rendering or platform changes verify a real frame on macOS ARM64 and AYN Thor when available. Check controller axes, pause/resume and frame times; explicitly flag untested paths. Keep the universal APK compatible with all four Android ABIs and the Windows x64 target. Never infer a successful launch from compilation alone.
