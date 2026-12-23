# ISSUES

This file tracks unresolved and recurring Lo work.
The [archive](ISSUES.archive.md) keeps complete closed entries. Select a new identifier only when it is absent from both files.
The [issue format](.mprlab/issues-md-format.md) defines entry syntax, priorities, and dependency references.

Each track below lists its issues in dependency order. Tracks can proceed independently.

| Track | Priority | Next issue | Sequence |
| --- | --- | --- | --- |
| Build and CI health | P1 | I019 | I019, B010 |
| Self-contained compiler and delivery | P0, P1 | F038 | F038, F039, F040, F041, F037, F042 |
| NVIDIA training | P1, P2 | P010 | P010, F009, F010, I001, F011 |
| Application language | P2 | P006 | P006, F018, F019, F020, F021, F022, F023, I012 |

F023 can start after F018. The first public release under F042 requires F037.

## BugFixes

- [ ] [B010] (P1) Retain the pinned Debian inputs of the compiler distribution
  Goal:
  Keep `make prepare-compiler-distribution` complete after a Debian point release.

  Current state:
  Preparation from an empty directory completed on December 22, 2026.
  The selected Debian URLs point to the live archive at `deb.debian.org`, including the package and source index files.
  Debian replaces these files at a point release, so a later preparation can stop as it did in B009.
  `tools/lodistribution/prepare.py` reads the URLs from `experiments/native-runtime-abi/platform-inputs.json` and `docs/evidence/native-runtime-abi/linux-host-dependencies.json`.

  Requirements:
  - Select dated Debian snapshot URLs with unchanged digests and byte counts.
  - Include the archive name and URL in each download and digest failure.
  - Reject an unavailable archive without a second source.

  Deliverables:
  - Add the corrected inputs, the diagnostic change, and its tests.

  Validation:
  - Complete `make prepare-compiler-distribution` from an empty repository-local directory.
  - Verify that a missing, truncated, or altered archive stops preparation with its name and URL.
  - Run `make test-compiler-distribution-tools`.

## Improvements

- [ ] [I001] (P1) {F007,F010} Qualify deterministic training with a small complete MVP
  Goal:
  Prove the complete training path through Lo's public CLI with reproducible software evidence.

  Requirements:
  - Implement the P001 design fixture with its selected `Forward`, `Loss`, and `TrainStep` signatures.
  - Use a dense network with two inputs, two ReLU units, and one linear output.
  - Use input rows `[-1,-1]`, `[-1,1]`, `[1,-1]`, and `[1,1]` with targets `0`, `2`, `1`, and `3`.
  - Set the first weight matrix to the identity, both hidden biases to zero, and output weights to `[0.25,0.25]`.
  - Set the output bias to zero.
  - Use mean squared error over all four rows and SGD with learning rate `0.05`.
  - Update all weights and biases for 200 steps through `List.fold` with explicit immutable state.
  - Use fixed input order and fixed initial values without a random initialization dependency.
  - Transfer inputs and initial Parameters once for the GPU path.
  - Keep forward operations, gradients, optimizer updates, and intermediate state on the selected backend.
  - Transfer final metrics and Parameters explicitly for host observation.
  - Add a separate short AdamW fixture with independently calculated expected updates from F007.
  - Record absolute and relative tolerances before test execution.
  - Use CPU execution, software simulation or emulation, and controlled backend failures as the acceptance environments.

  Deliverables:
  - Add the example, independent numerical references, CLI integration tests, and a reproducible validation recipe.
  - Record source revision, backend, compiler, library versions, numeric profile, inputs, and observed results.
  - Record device execution and performance as unmeasured when the software environment cannot establish them.

  Validation:
  - Verify the example through `lo parse`, `lo check`, `lo inspect`, `lo build`, and the `run` command of the produced executable.
  - Verify initial predictions `[0,0.25,0.25,0.5]` and initial mean squared error `2.46875`.
  - Verify the first SGD output weights `[0.33125,0.35625]` and output bias `0.125` within the accepted FP32 tolerance.
  - Verify finite gradients and loss at every step.
  - Verify final mean squared error below `0.001` after 200 updates.
  - Compare CPU and software GPU-backend losses, gradients, and final Parameters under the P001 numerical contract.
  - Repeat each fixed configuration three times and verify its specified reproducibility result.
  - Verify transfer receipts show no implicit host transfers between training steps.
  - Verify bounded live allocation across repeated steps and release after completion or failure.
  - Verify invalid shapes, unsupported operations, unavailable devices, transfer failures, and deferred failures through CLI diagnostics.
  - Run the affected `make test-native` and `make test-conformance` cases at the implementation completion checkpoint.

  Current state:
  The CPU part of this path is implemented under F002 through F007 and I008.
  On December 22, 2026, the compiled [CPU training example](examples/training_cpu.lo) returned initial loss `2.46875` and final loss `0.00013215476064942777`.
  I002 completed the same network and procedure for Metal.
  The remaining scope is the NVIDIA backend and its software acceptance under F009 and F010.

- [ ] [I012] (P2) {F022,F023} Qualify complete application development
  Goal:
  Demonstrate the selected language extensions in maintained applications.

  Requirements:
  - Cover a multi-module CLI, an HTTP service, and a training application with checkpoint resumption.
  - Use user-defined types, generics, packages, library modules, and development tools.
  - Preserve explicit capabilities, deterministic inputs, and offline compilation.

  Deliverables:
  - Add applications, documented commands, conformance coverage, and measured acceptance evidence.

  Validation:
  - Build all applications offline with the installed distribution on both supported targets.
  - Execute artifacts without Lo and compare independent expected results.
  - Verify package errors, denied capabilities, execution limits, and diagnostics across modules.
  - Verify the formatter, test runner, editor navigation, and source-level debugging on these applications.

- [ ] [I019] (P1) Limit the hosted workflow to focused checks
  Goal:
  Keep full CI under explicit user or delivery authority.

  Current state:
  The [hosted workflow](.github/workflows/ci.yml) runs `make ci` for every push and pull request.
  The [core policy](.mprlab/POLICY.md) reserves full CI for authorized delivery or an explicit user request.
  The Governor check reports this workflow as an error.
  A pull-request branch starts the same gate twice. One such push run took 88 minutes on November 26, 2026.

  Requirements:
  - Run a focused unit suite for pushes and pull requests.
  - Select the suite and its triggers without duplicate runs for one commit.
  - Keep `make ci` available for an explicit request and for the F042 delivery phases.
  - Avoid native toolchain preparation when the selected suite does not use it.

  Deliverables:
  - Update the workflow and the documents that describe its scope.

  Validation:
  - Verify that the Governor check reports no workflow error.
  - Verify that one pull-request commit starts one run and that a failing unit test fails that run.

## Maintenance

### Recurring

- [ ] [M400R] (P2) Backlog hygiene and archive
  Goal:
  Keep the issue tracker reliable, readable, and focused on active work while preserving resolved history in the appropriate archive.

  Requirements:
  - Cadence: run weekly during active development and before each release cut.
  - Validate section names, identifier prefixes, recurrence suffixes, priority markers, dependencies, and duplicate IDs against the current `issues-md-format.md`.
  - Reconcile stale statuses, duplicate issues, broken references, obsolete instructions, and entries filed under the wrong section.
  - Move completed non-recurring history to the repository issue archive or durable documentation when the active tracker becomes noisy.
  - Keep active, blocked, planning, and recurring entries visible in `ISSUES.md`.

  Deliverables:
  - Normalized `ISSUES.md` structure and statuses.
  - Updated issue archive or docs when completed entries are removed from the active tracker.
  - A short `Last run:` note summarizing the cleanup and any follow-up issues filed.

  Validation:
  - Re-read `ISSUES.md` after edits and confirm every issue is under the right section with a unique section-aware ID.
  - Confirm recurring entries remain open and keep the `R` suffix.
  - Confirm no active, blocked, recurring, or planning work was archived.

  Last run: December 22, 2026.
  The run moved 59 closed issues and the D001 through D003 records to the [archive](ISSUES.archive.md).
  It grouped the active entries under the canonical sections and filed B009, I019, and P010.

- [ ] [M401R] (P2) Polish open issues
  Goal:
  Keep unresolved work executable by making each open issue concrete, ordered, and testable.

  Requirements:
  - Cadence: run weekly during active development and before handing a repo to automated execution.
  - Review every unresolved non-recurring issue for missing context, dependencies, repro steps, acceptance criteria, and validation expectations.
  - Make priorities concrete and ensure each open issue has actionable deliverables.
  - Merge duplicate open issues or add explicit dependency links when separate entries must remain.
  - Do not close or implement issues as part of this polish pass unless that work is separately requested.

  Deliverables:
  - Open issues with enough detail for a person or agent to execute without rediscovery.
  - New or updated dependency markers where ordering matters.
  - A short `Last run:` note listing the number of issues polished and any blockers found.

  Validation:
  - Sample the open entries after the pass and confirm each has clear next actions and validation expectations.
  - Confirm no recurring runbook was marked complete.
  - Confirm duplicates were merged or explicitly cross-referenced.

  Last run: December 22, 2026.
  The run reviewed all 18 open non-recurring issues. No issue met its acceptance criteria for closure.
  It corrected obsolete requirements or recorded current state in P006, F009, I001, F041, and F042.

- [ ] [M402R] (P2) Architecture and policy review
  Goal:
  Catch architecture, policy, and workflow drift before it becomes hidden maintenance debt.

  Requirements:
  - Cadence: run monthly, before large refactors, and after major framework or runtime changes.
  - Review the codebase, docs, and workflow against `AGENTS.md`, `POLICY.md`, stack guides, and the current architecture notes.
  - Look for drift from forward-only contracts, edge-validation boundaries, smart-constructor usage, testing policy, and module ownership.
  - Record findings as new Maintenance issues with concrete scope, priority, and validation.
  - Close the pass with a no-action note only when the review finds no actionable drift.

  Deliverables:
  - New Maintenance issues for each actionable architecture or policy drift finding.
  - Updated notes on areas reviewed and areas intentionally left unchanged.
  - A short `Last run:` note with the review scope and outcome.

  Validation:
  - Confirm every finding is represented as an issue with owner-readable context and validation criteria.
  - Confirm no implementation changes were mixed into the review runbook unless separately requested.
  - Confirm all recurring runbooks remain open.

- [ ] [M403R] (P1) Dependency and security audit
  Goal:
  Keep third-party dependencies, runtime versions, and security-sensitive configuration within the current supported contract.

  Requirements:
  - Cadence: run weekly for active apps and before each release cut.
  - Inspect package managers, lockfiles, language toolchains, container bases, and generated clients for known vulnerabilities or stale direct dependencies.
  - Review auth, secret, CORS, CSP, SQL, network, and permission-sensitive configuration for drift from the current contract.
  - Prefer current supported dependencies; do not add compatibility shims for obsolete dependency behavior.
  - File separate Maintenance or BugFix issues for each actionable vulnerability, unsupported runtime, or security-contract gap.

  Deliverables:
  - Documented audit commands or data sources used for the pass.
  - Updated issues for each actionable dependency or security finding.
  - A short `Last run:` note with clean result or follow-up issue IDs.

  Validation:
  - Rerun the repository-native audit, lint, or dependency checks used for the pass.
  - Confirm every finding is either filed, fixed under a separate issue, or explicitly marked not applicable with evidence.
  - Confirm no secrets or private payloads were written into the tracker.

- [ ] [M404R] (P1) CI, release, and artifact health
  Goal:
  Keep the repository's validation, release, publication, and generated artifact surfaces trustworthy.

  Requirements:
  - Cadence: run before every release, publish, or deploy, and weekly for critical services.
  - Verify repository-native CI, lint, format, coverage, release, publish, Docker image, Pages, and artifact workflows still match the documented contract.
  - Check generated artifacts, release tags, published images, and Pages outputs for source-to-public drift.
  - File concrete follow-up issues for failing gates, stale artifacts, missing release prerequisites, or undocumented workflow changes.
  - Do not perform production deployment from this runbook unless the operator explicitly requests that deployment.

  Deliverables:
  - Recorded gate status and artifact surfaces inspected.
  - Follow-up issues for each reproducible CI, release, publish, or artifact drift problem.
  - A short `Last run:` note with commands run and any skipped surfaces.

  Validation:
  - Use repository-native `make` targets or documented release helpers for checks.
  - Confirm release and deployment ownership boundaries remain separate.
  - Confirm public or published artifacts match the intended source revision when that surface is inspected.

- [ ] [M405R] (P1) Code contract and static hygiene
  Goal:
  Keep source contracts explicit, current, and statically guarded against policy drift.

  Requirements:
  - Cadence: run monthly and before large refactors.
  - Scan for dead code, unused exports, duplicated literals, silent fallbacks, legacy aliases, compatibility reads, and zero-but-invalid domain states.
  - Check static analysis, coverage, schema, and contract guards that are supposed to prevent drift.
  - File focused Maintenance issues for each concrete violation instead of broad cleanup placeholders.
  - Keep the current canonical contract only; do not preserve obsolete behavior unless a product requirement explicitly says so.

  Deliverables:
  - Issue entries for each actionable static hygiene or contract violation.
  - Notes on static tools, searches, and contract guards used during the pass.
  - A short `Last run:` note with clean result or follow-up issue IDs.

  Validation:
  - Rerun the relevant static checks, contract tests, or repository searches used to identify drift.
  - Confirm every finding has a narrow follow-up issue and does not duplicate existing backlog work.
  - Confirm no implementation changes were mixed into the audit unless separately requested.

- [ ] [M406R] (P1) Production drift and health
  Goal:
  Detect when production, public, or scheduled runtime state has drifted from the intended repository contract.

  Requirements:
  - Cadence: run weekly for deployed services and after each publish or deploy.
  - Compare current source, runtime configuration, published images, public routes, scheduled jobs, and health checks for drift.
  - Inspect real operator-facing surfaces rather than assuming merged source is deployed.
  - File follow-up issues for stale images, stale Pages output, missing routes, failed monitors, invalid production config, or undocumented runtime differences.
  - Stop before production deploy or destructive operator actions unless the operator explicitly requests them.

  Deliverables:
  - Recorded source revision, public artifact, route, image, or health surfaces inspected.
  - Follow-up issues for each source-to-runtime drift finding.
  - A short `Last run:` note with evidence links or commands used.

  Validation:
  - Verify inspected production or public surfaces directly where access is available.
  - Confirm any deploy-required finding is filed with the exact publish/deploy boundary and owner.
  - Confirm no production state was changed by the audit unless explicitly requested.

- [ ] [M407R] (P2) Documentation and runbook hygiene
  Goal:
  Keep durable documentation and runbooks aligned with the current behavior users and operators actually rely on.

  Requirements:
  - Cadence: run before release cuts and after merge bursts that change user-facing or operator-facing behavior.
  - Review README, ARCHITECTURE, PRD, CHANGELOG, docs, runbooks, setup guides, and local workflow notes for stale behavior or missing new contracts.
  - Update docs when closed issues changed durable behavior, public APIs, operator workflows, release semantics, or deployment expectations.
  - Remove or rewrite stale instructions instead of preserving obsolete alternatives.
  - File separate issues for documentation gaps that require product or implementation decisions.

  Deliverables:
  - Updated documentation or filed follow-up issues for each gap.
  - A short `Last run:` note listing docs inspected and changes made.
  - Cross-references from archived issue history to durable docs when useful.

  Validation:
  - Check links, command names, paths, and public contract descriptions touched by the pass.
  - Confirm docs describe the current canonical path only.
  - Confirm issue archive and active tracker references remain consistent.

  Last run: December 22, 2026.
  The run searched the README, specification, guides, and design documents for removed commands, removed APIs, obsolete paths, and stale status statements.
  It checked local links, all 190 catalog names in the operation reference, and 238 `lo` source blocks.
  It corrected statements about the removed Go interpreter, completed plans, and the NVIDIA route.

## Features

### NVIDIA backend

The [training extension design](docs/training-extension-design.md) owns the numeric and device contracts for this track.
P010 must replace its execution route before F009 starts.

- [ ] [F009] (P1) {P010,F007,F008} Lower checked tensor graphs to NVIDIA operations
  Goal:
  Execute the accepted tensor operation set through a defined NVIDIA backend.

  Requirements:
  - Select one canonical route from Lo's checked IR to CUDA library calls and compiled kernels.
  - Use a reviewed cuBLAS or cuBLASLt mapping for matrix multiplication.
  - Add kernels for the remaining accepted operations, including derivative and optimizer arithmetic.
  - Record support by operation, dtype, layout, shape constraints, and target architecture.
  - Validate backend support before execution and report unsupported nodes with source spans.
  - Preserve data dependencies, branch regions, fallibility, source evaluation order, and commit boundaries during lowering.
  - Keep repeated training steps on device after explicit input transfers.
  - Allow fusion or buffer reuse only when results, failures, and value semantics remain unchanged.
  - Specify build inputs and artifact identity with the accepted toolchain and backend configuration.

  Deliverables:
  - Add the selected backend, build instructions, support matrix, and graph-to-operation inspection evidence.

  Validation:
  - Compile representative forward, derivative, and optimizer graphs with the selected NVIDIA toolchain.
  - Verify shapes, strides, transpose flags, dtypes, and dependency order at the library boundary.
  - Compare lowered execution in software with the CPU reference under the accepted numerical contract.
  - Verify that unsupported nodes produce a diagnostic rather than an implicit CPU execution path.
  - Record simulator coverage and unmeasured device behavior separately from compilation evidence.

  Current state:
  The P001 route executes graphs in the Go interpreter and links CUDA through cgo and a Go build tag.
  I018 removed that interpreter and the Go device execution.
  The Rust runtime supplies `cuda-sim:0` transfers only and reports `Device.Unavailable` for authorized `cuda:0` access.
  P010 must select the replacement route before this implementation starts.

- [ ] [F010] (P1) {F009} Preserve Lo semantics during asynchronous execution
  Goal:
  Keep device scheduling, synchronization, and failures consistent with Lo's observable execution rules.

  Requirements:
  - Define internal stream and event dependencies without new Lo concurrency syntax.
  - Complete required synchronization before host observation, returned values, resource release, and dependent commit activation.
  - Resolve earlier fallible work before any later observable boundary operation.
  - Preserve source-order error selection when independent operations fail in a different completion order.
  - Translate recoverable launch, transfer, and library failures into stable `Error.kind` values.
  - Retain originating graph nodes, operations, device context, and available source spans for deferred failures.
  - Define the handling of device loss and unusable contexts, including cleanup and later-call rejection.
  - Keep authorization denial, cancellation, and execution limits as host diagnostics under the accepted P001 contract.
  - Prevent result publication and later commits after an unresolved failure.
  - Expose backend selection, transfer boundaries, possible errors, and synchronization boundaries through inspection.
  - Specify deterministic reductions, library configuration, and accumulation precision for each supported execution profile.

  Deliverables:
  - Add scheduling rules, failure mappings, cleanup behavior, and inspection-schema extensions.

  Validation:
  - Inject out-of-order completions and verify identical published values and ordered effects.
  - Inject immediate and deferred failures and verify the originating trace and selected handler.
  - Verify that an earlier device failure prevents a later file commit.
  - Verify cancellation and policy denial bypass Lo handlers and release resources.
  - Repeat the same graph under fixed backend inputs and verify the P001 reproducibility contract.

- [ ] [F011] (P2) {I001} Add explicit mixed-precision training
  Goal:
  Extend the validated FP32 path with reviewed precision choices.

  Requirements:
  - Validate proposed FP16 and BF16 storage separately from compute and accumulation precision.
  - Specify explicit conversions, FP32 master Parameters, optimizer-state precision, and reduction precision.
  - Define overflow detection, loss scaling, gradient unscaling, and skipped-step state transitions.
  - Specify whether reduced-precision matrix modes, including TF32, are permitted in each execution profile.
  - Report unsupported precision requests explicitly under the selected backend contract.

  Deliverables:
  - Add the precision policy, numeric signatures, backend mappings, and mixed-precision fixtures.

  Validation:
  - Compare loss, gradients, and Parameter updates with the FP32 reference with fixed absolute and relative tolerances.
  - Verify overflow and underflow fixtures with the specified loss-scaling state transitions.
  - Verify that a skipped update preserves Parameters and changes only the state specified by the policy.
  - Record precision limitations of the selected software validation environment.

### Application language

The [language evolution plan](docs/standalone-compiler-plan.md#language-evolution) owns the sequence for these extensions.

- [ ] [F018] (P2) {P006,I011,I018} Add modules and explicit visibility
  Goal:
  Compose programs from multiple source modules.

  Requirements:
  - Implement the selected import and visibility rules.
  - Preserve deterministic resolution and diagnostics across modules.
  - Propagate effects, fallibility, and capability summaries across every imported flow.
  - Reject import cycles under the selected contract and prevent import-time execution.

  Deliverables:
  - Add parser, resolver, verifier, inspector, and native module support.

  Validation:
  - Execute a multi-module CLI and service through public commands.
  - Reject inaccessible names, invalid cycles, hidden effects, and malformed imports with source diagnostics.
  - Verify native results against independent expectations on supported targets.

- [ ] [F019] (P2) {F018,P006} Add user-defined records and tagged variants
  Goal:
  Express application data with checked user-defined types.

  Requirements:
  - Implement the selected type identity and constructor rules.
  - Preserve immutable fields and checked projections.
  - Require exhaustive matching under the selected variant contract.

  Deliverables:
  - Add type declarations, construction, pattern checks, runtime values, and native representations.

  Validation:
  - Execute imported type declarations and nested variants through the public CLI.
  - Reject missing fields, invalid alternatives, incomplete matches, and identity mismatches.
  - Verify stable error context and native behavior against independent expectations.

- [ ] [F020] (P2) {F019,P006} Add generics with bounded specialization
  Goal:
  Reuse typed flows and data without runtime type ambiguity.

  Requirements:
  - Implement the selected type parameter and specialization rules.
  - Preserve effects, fallibility, and callback restrictions through specialization.
  - Bound specialization count and generated code size.

  Deliverables:
  - Add generic checking, specialization, diagnostics, and native generation.

  Validation:
  - Execute generic collection and variant examples across module boundaries.
  - Reject invalid type arguments and effect constraints.
  - Verify deterministic limit failures for excessive specialization.
  - Compare native results and errors with independent expectations on supported targets.

- [ ] [F021] (P2) {F018,F020,P006} Add reproducible offline packages
  Goal:
  Build applications from exact local dependency inputs.

  Requirements:
  - Implement one package manifest and lockfile contract.
  - Separate dependency retrieval from compilation.
  - Validate dependency identities and reject absent or changed locked inputs.
  - Prohibit build scripts that obtain implicit capabilities or execute during import.

  Deliverables:
  - Add package commands, local dependency bundles, resolution, and diagnostics.

  Validation:
  - Build a multi-package application offline from an empty compiler cache.
  - Reject missing, corrupt, conflicting, and cyclic dependency inputs under the selected contract.
  - Verify equivalent builds after package relocation.

- [ ] [F022] (P2) {F021} Add the initial application standard library
  Goal:
  Support reusable text, collections, JSON, file, and HTTP application operations.

  Requirements:
  - Specify each public operation before implementation.
  - Preserve explicit capabilities, immutable values, fallibility, and resource limits.
  - Use the selected modules and package contract.

  Deliverables:
  - Add maintained library modules, examples, public signatures, and diagnostics.

  Validation:
  - Execute CLI, service, and training applications with the library offline.
  - Verify malformed input, denied capabilities, limits, and cancellation through public commands.
  - Compare native behavior with independent expectations on supported targets.

- [ ] [F023] (P2) {F018,I011} Add formatter, test runner, editor, and debug support
  Goal:
  Make multi-module application development practical.

  Requirements:
  - Use the canonical parser and source locations in every tool.
  - Preserve program meaning during formatting.
  - Expose structured diagnostics, navigation, and source-level debug information.
  - Execute tests with explicit capabilities and reproducible inputs.

  Deliverables:
  - Add formatter and test commands, editor integration, and native debug support.

  Validation:
  - Verify formatting idempotence and unchanged checked behavior.
  - Verify navigation and diagnostics across imported modules.
  - Verify source locations for native breakpoints and error traces.
  - Run the test command offline with declared grants and controlled failures.

### Self-contained compiler

The [implementation design](docs/self-contained-compiler-design.md) owns the architecture and acceptance gates.

- [ ] [F037] (P0) {P008,F041} Implement and qualify the self-contained native compiler
  Goal:
  Supply a compiler executable that converts Lo source into native machine code without external development tools or companion compiler files.

  Requirements:
  - Implement the [self-contained compiler contract](docs/self-contained-compiler.md) in any selected language.
  - Preserve current syntax, diagnostics, effects, resource limits, authority, and native behavior.
  - Include the complete non-OS compiler closure in the compiler executable.
  - Permit only the target OS loader and declared system libraries as external software dependencies.
  - Remove producer toolchain dependence from execution of the built compiler.
  - Reject dependence on external backend executables, runtime archives, SDK files, or companion manifests.
  - Remove obsolete compiler routes after the replacement passes acceptance.

  Deliverables:
  - Add the self-contained executable, its producer workflow, isolated acceptance, and complete dependency records.

  Validation:
  - Copy only the compiler executable and Lo inputs into an environment with the declared OS components.
  - Deny producer tools, companion files, caches, and network access during native compilation.
  - Execute the resulting machine-code programs without the compiler or Lo source.
  - Exercise independent programs and the complete language corpus.
  - Verify file, tool, library, and network isolation after relocation with empty build state.
  - Complete required repository checks and independent implementation review.

  Current state:
  The compiler frontend and transformations use Go.
  Native builds invoke packaged LLVM and LLD and link the precompiled Rust runtime.
  F017 and I011 completed the earlier offline distribution scope only.
  Their completion does not satisfy F037.

- [ ] [F038] (P0) {P008} Produce the embedded compiler payload
  Goal:
  Supply deterministic embedded backend, runtime, platform, and identity resources for every supported compiler variant.

  Requirements:
  - Use the [P008 producer design](docs/self-contained-compiler-design.md#payload-representation-and-producer).
  - Verify fresh source, ABI, tool, runtime, and platform identities before payload construction.
  - Pin the complete Darwin and Linux frontend and backend dependency inventories.
  - Keep all non-OS compiler dependencies inside the payload.
  - Deduplicate identical content and preserve LLD driver identities.
  - Enforce the selected index, member, and payload limits with deterministic gzip output.
  - Preserve notices, source provenance, and corresponding-source obligations.

  Deliverables:
  - Add the payload producer, canonical index, embedded Go package, and per-variant inventories.

  Validation:
  - Start with producer integration cases for missing members, altered bytes, stale ABI, and incomplete dependency graphs.
  - Verify identical payload bytes from identical pinned inputs.
  - Reject truncated data, duplicate member names, traversal paths, and size overflow.
  - Inspect every resulting frontend and backend import against its declared OS or embedded origin.
  - Record compressed size, expanded size, and source identity without claiming final compiler acceptance.

- [ ] [F039] (P0) {F038} Materialize embedded compiler resources with owned cleanup
  Goal:
  Supply verified private compiler inputs for one bounded native build invocation.

  Requirements:
  - Use the [P008 ownership design](docs/self-contained-compiler-design.md#runtime-interfaces-and-ownership).
  - Admit the embedded index once and select only required members.
  - Stream decompression with exact length, digest, cancellation, and resource checks.
  - Verify every selected member before backend execution.
  - Keep all extracted files, aliases, and backend diagnostics inside the invocation workspace.
  - Use no persistent materialization cache or caller-supplied compiler payload.
  - Join owned backend processes before workspace removal and output publication.

  Deliverables:
  - Add admitted bundle types, bounded materialization, workspace ownership, and cleanup diagnostics.

  Validation:
  - Exercise the real resource entry point with injected corruption, cancellation, and filesystem failures.
  - Verify malformed compression, trailing bytes, concatenated streams, alias isolation, concurrency, and interrupted extraction.
  - Verify tool cleanup and previous-output preservation on cancellation and publication failure.
  - Preserve destination-local staging and linker cleanup when the build root uses another filesystem.
  - Use actual embedded backend members in integration coverage.

- [ ] [F040] (P0) {F039} Use the embedded payload for native compilation
  Goal:
  Compile Lo source through one embedded native backend route without companion file discovery.

  Requirements:
  - Use the [P008 transition design](docs/self-contained-compiler-design.md#product-integration-and-forward-transition).
  - Replace external manifest admission with the owned embedded selection.
  - Remove installed-directory discovery, external toolchain flags, and compatibility dispatch.
  - Preserve lowering, numeric behavior, link recipes, diagnostics, and atomic output publication.
  - Include resource admission and extraction in the existing build deadline.
  - Clear inherited toolchain and loader controls from child execution.
  - Bind compiler receipts and semantic identities to the consumed payload.
  - Add the embedded inventory command without a source file or backend extraction.

  Deliverables:
  - Update the builder, CLI, native fixtures, semantic tooling, and development build integration.

  Validation:
  - Start with a public build that fails when the current companion installation is inaccessible.
  - Verify successful native builds through embedded resources on both targets.
  - Verify removed options, corrupt payloads, hostile environments, cancellation, and prior-output preservation.
  - Verify the pinned driver plan uses no external assembler, SDK, configuration, or signing tool.
  - Run focused native semantic and resource-lifetime coverage.

- [ ] [F041] (P0) {F040} Deliver and verify isolated compiler executables
  Goal:
  Deliver one compiler executable per host and variant with executable-only dependency acceptance.

  Requirements:
  - Replace runtime package-directory assumptions in producers, Make targets, and acceptance helpers.
  - Admit only the compiler executable, Lo inputs, output workspace, and declared OS components during compilation.
  - Deny producer directories, companion files, caches, undeclared executables, and network access.
  - Retain separate compiler host and generated-application dependency records.
  - Preserve source and license records without runtime dependence on those records.

  Deliverables:
  - Add executable-only delivery, isolated acceptance, relocation coverage, and updated compiler documentation.

  Validation:
  - Verify all seven compiler-variant and target pairs from the selected matrix through software environments.
  - Include both software targets and the Metal target from the Darwin Metal compiler variant.
  - Execute generated artifacts separately without the compiler or source files.
  - Verify dependency guards, child execution, loaded libraries, relocation, and empty build state.
  - Record compiler and payload hashes, resource use, cold build time, and cleanup outcomes.
  - Keep F037 open for final corpus, performance, and independent qualification.

- [ ] [F042] (P1) {F041} Add staged GitHub delivery for compiler executables
  Goal:
  Supply downloadable Lo compiler artifacts through the standard release, publish, and deploy targets.

  Requirements:
  - Use the [GitHub delivery plan](docs/github-delivery-plan.md) and installed Gateway declaration contract.
  - Reconcile Lo manifest policy with the admitted artifacts, publications, and targets catalogs.
  - Reconcile external-operation policy for explicitly authorized GitHub delivery. Keep local task files and validation output inside Lo.
  - Keep Lo artifact names, variants, build rules, version policy, and acceptance in this repository.
  - Use calendar versioning for compiler releases, as the [core policy](.mprlab/POLICY.md) requires.
  - Add the selected manifest and root release, publish, and deploy delegates.
  - Include embedded payload construction before frontend compilation for each declared variant.
  - Preserve sealed source identities, immutable assets, checksums, notices, and corresponding-source obligations.
  - Consume release and publication receipts without manual digest transfer or artifact rebuilds.
  - Use GitHub artifact delivery as the initial deployment target.
  - Declare the landing page in the manifest, then remove its publication workflow and policy exception.
  - Keep public release operations outside implementation acceptance.

  Deliverables:
  - Add repository-owned lifecycle wiring, artifact declarations, controlled integration fixtures, and operator documentation.
  - Document download verification and consumer compilation acceptance separately from delivery status.

  Validation:
  - Verify public lifecycle entry points with controlled GitHub protocol responses before production publication.
  - Validate the complete compiler declaration through the installed Gateway, including all three variants.
  - Reject incomplete payloads, stale source, changed artifacts, mismatched identities, and uncertain publication outcomes.
  - Verify retries, phase order, receipt reuse, and preservation of the selected release.
  - Verify every supported compiler variant through F041 acceptance fixtures.
  - Complete applicable repository checks and independent review.

  Public operation:
  The first public release requires F037 qualification and the operational checks in the delivery plan.

  Current state:
  On December 22, 2026, the repository had no deployment manifest, no `release`, `publish`, or `deploy` target, no release tag, and no GitHub release.
  Lifecycle wiring can start before F041 closes. Closure requires the F041 acceptance fixtures.

## Planning

- [ ] [P006] (P2) {P004} Specify modules, user types, generics, and packages
  Goal:
  Define application composition while preserving Lo effects and immutable values.

  Requirements:
  - Define modules, visibility, imports, type identity, records, and tagged variants.
  - Define exhaustive matching and bounded generic specialization.
  - Reconcile exhaustive variant matching with the current matcher operations. `Match.new` requires a default handler and selects through Boolean predicates.
  - Preserve transitive effects, callback restrictions, fallibility, and explicit capability grants.
  - Prohibit import-time effects and network access during compilation.
  - Define one package manifest, exact lockfile identities, and offline dependency inputs.
  - Keep recursion, closures, concurrency, and foreign-function access outside this specification.

  Deliverables:
  - Add specifications and accepted multi-module CLI, service, and training examples.

  Validation:
  - Review positive and negative examples for every new rule.
  - Verify that package boundaries cannot hide effects or grant capabilities.
  - Resolve each syntax and semantic decision before its dependent feature starts.

  Current state:
  P004 is closed, so this issue has no open prerequisite.
  F018 through F022 depend on this specification.

- [ ] [P010] (P1) {P001,I018} Select the NVIDIA route for the Rust runtime
  Goal:
  Replace the obsolete NVIDIA execution decision before F009 starts.

  Current state:
  The [P001 NVIDIA contract](docs/training-extension-design.md#nvidia-backend-contract) selects the Go interpreter, cgo, and a `make build-cuda` target for Linux x86_64.
  I018 removed the Go interpreter. The current compiler supports Darwin arm64 and Linux arm64.
  The numeric profile, cuBLAS mapping, operation set, and failure rules do not depend on the interpreter.

  Requirements:
  - Select the CUDA integration boundary in the Rust runtime and its build inputs.
  - Select the host architecture and decide whether Linux x86_64 becomes a compiler target.
  - Define the compiler variant and its relation to the embedded payload under F038 through F041.
  - Confirm the pinned CUDA versions and retain the accepted numeric and failure contracts.
  - Keep software simulation as sufficient acceptance evidence, without a physical-device prerequisite.

  Deliverables:
  - Update the NVIDIA contract and correct the F009, F010, and I001 requirements that depend on it.

  Validation:
  - Verify each selected build input against current source and vendor documentation.
  - Complete independent design review before F009 implementation.
