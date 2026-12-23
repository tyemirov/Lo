# Lo

![Lo logo](assets/lo-logo-horizontal.svg)

**Lo is a typed, general-purpose dataflow language for AI agents.**

Language models are good at proposing workflows, but unsafe as direct executors of arbitrary Python, shell scripts, browser automation, or raw API calls. Lo gives agents a small declarative language for producing action graphs that can be parsed, type-checked, inspected, approved, and executed by a trusted runtime.

Lo gives an execution contract between an AI planner, a verifier, and a runtime.
Its language contract applies across applications.
Lo programs contain file selection, retention rules, command arguments, output formats, and exit policy.
Language operations supply typed contracts for values, control flow, and host access across applications.

Start with the [Lo documentation](docs/README.md) for philosophy, syntax, individual operations, and host integration.
The [Lo Language Reference](specification.md) defines the normative language contract.
The [adapter design](docs/adapter-design.md) defines the shared contract for File, HTTP, and Process.
Its [implementation plan](docs/adapter-plan.md) records implementation status and remaining work.

## Status

Lo implements the **v0.4 language contract**, with native compilation, CPU and Metal training, explicit device transfers, and model checkpoints.

The [implemented contract](specification.md#version-and-scope) includes File, HTTP, and Process adapters with explicit grants and activation results.
It also includes Console commits, terminal results, and declared application options.
This version records the implemented language.
The [planned features](specification.md#planned-features) are outside v0.4.
They include NVIDIA arithmetic, mixed precision, modules, user-defined types, generics, packages, and development tools.

The reference implementation has a Go frontend, verifier, checked execution graph, and static inspector.
The parser and verifier accept all six specification examples.
`lo check` validates built-in signatures, flows, fallibility, and transitive effects.
`lo inspect` reports effects, targets, error kinds, and capability requirements without program execution.
`lo build` compiles checked programs into executables with immutable values, typed errors, and explicit host authority.
The executable supplies `run` and `serve` commands through the single Rust runtime.
The six implementation stages passed their integration tests.
The [implementation audit](docs/implementation-audit.md) records the completed requirements and validation evidence.

The accepted [compiler design and implementation plan](docs/compiler-design.md) selects Go and a typed execution graph.
It specifies compiler stages, package boundaries, diagnostics, inspection, acceptance criteria, and open language decisions.

`lo build` creates standalone native executables with LLVM and a static Rust runtime.
Artifacts support the current operations, CPU training, File workflows, and HTTP services.
The [native compilation contract](docs/native-compilation-contract.md) defines toolchain requirements, limits, and artifact construction.
F001 qualified the previous Go-generation implementation on macOS arm64 and Linux arm64.
Its [historical acceptance report](docs/native-compilation-results.md) records those measurements.
I011 completed qualification under the [focused acceptance update](docs/standalone-compiler-plan.md).

The [required self-contained compiler](docs/self-contained-compiler.md) can use any implementation language.
Once built, it must compile Lo source into native machine code without external tools, SDKs, runtimes, or companion compiler files.
Only the target OS loader and system libraries are permitted host dependencies.
P008 selects the [embedded payload design](docs/self-contained-compiler-design.md).
F038 through F041 track implementation. F037 retains final qualification.

The selected [training extension design](docs/training-extension-design.md) defines FP32 tensors, reverse-mode autodiff, immutable optimizer state, and explicit device execution.
P001 completed the design task.
F002, F003, and F004 implement binary64 arithmetic, immutable FP32 tensors, shape checks, and the CPU operation set.
The [forward example](examples/tensor_forward.lo) executes a two-layer ReLU network and returns loss from mean squared error `3`.
F005, F006, and F007 add reverse-mode autodiff, immutable Parameters, gradient operations, SGD, and AdamW.
The [CPU training example](examples/training_cpu.lo) completes 200 SGD updates and reduces loss from `2.46875` to `0.00013215476`.
The [XOR tutorial](docs/xor-neural-network.md) adds a small neural network that learns all four XOR inputs.
Its [CPU example](examples/xor_cpu.lo) and [Metal example](examples/xor_metal.lo) use two ReLU units and 500 SGD updates.
The [checkpoint workflow](docs/model-checkpoints.md#execution) saves trained Parameters for separate inference and restores complete SGD or AdamW state.
The XOR examples save after 250 updates and resume for another 250 updates on CPU or Metal.
F008 supplies device grants, explicit transfers, and a resource ledger in native execution.
The [device resource contract](docs/device-resources.md) records the implementation and software validation.
P002 adds the [Metal implementation plan](docs/metal-backend-plan.md).
F012 supplies explicit Apple GPU transfers through the Metal runtime.
The [Metal transfer contract](docs/metal-transfers.md) defines the build, device profile, and validation evidence.
F013 adds [Metal arithmetic, derivatives, gradient operations, and optimizers](docs/metal-arithmetic.md).
F014 adds [standalone Metal artifacts](docs/native-metal.md).
I002 qualifies [complete Metal training](docs/metal-training.md) through controlled software tests and standalone artifacts.
The [Metal training example](examples/training_metal.lo) completes 200 SGD updates with six uploads and six downloads.
F009, F010, F011, and I001 retain NVIDIA arithmetic, deferred execution, later precision work, and complete NVIDIA training acceptance.
P010 must first select an NVIDIA route for the Rust runtime.
The [native benchmark guide](docs/native-benchmarks.md) defines current execution and resource measurements.
The [training benchmark](docs/training-benchmark.md) retains historical training results.
The [native acceptance report](docs/native-compilation-results.md) records historical comparisons, including CPU training.

This repository is public early so the design can be evaluated as an AI-agent execution language. It is not production-ready.

## Build and Validate

The [standalone compiler plan](docs/standalone-compiler-plan.md) defines the native compiler and planned language extensions.
The [backend experiment](docs/native-backend-experiment.md) records LLVM and Cranelift probe results separately from compiler acceptance.
The [installed compiler distribution](docs/compiler-distribution.md) supplies offline compilation for both supported hosts and targets.
No Go, Rust, C compiler, or developer SDK installation is necessary for installed builds.
Go is necessary to build the compiler frontend from this repository.
An explicit native toolchain manifest is necessary for development program builds.
The [native lowering path](docs/native-lowering.md) adds `lo build --emit llvm` for LLVM modules.
Module emission uses no external compiler tools.
Installed executable builds use the packaged LLVM backend, linker, static runtime, and platform inputs.

The Makefile requires Go 1.27.1 or later and keeps tool state under `_scratch/build-state/`.
For executable builds, set `LO_BUILD_ROOT` to that absolute directory.
The qualified platforms are macOS on arm64 and Linux on arm64.
A Darwin arm64 host is necessary for the following developer preparation procedure.
For Linux installation, use the [distribution guide](docs/compiler-distribution.md).

```bash
make prepare-native-runtime </dev/null
make build-native-runtime </dev/null
make build </dev/null
./bin/lo parse examples/http_division.lo --format json
./bin/lo check examples/list_sum.lo
./bin/lo inspect examples/agent_file_workflow.lo --format json
LO_BUILD_ROOT="$PWD/_scratch/build-state" ./bin/lo build examples/list_sum.lo \
  --toolchain _scratch/native-runtime/distribution/toolchain.json \
  --output ./bin/list-sum
./bin/list-sum run
LO_BUILD_ROOT="$PWD/_scratch/build-state" ./bin/lo build examples/tensor_forward.lo --toolchain _scratch/native-runtime/distribution/toolchain.json --output ./bin/tensor_forward
./bin/tensor_forward run
LO_BUILD_ROOT="$PWD/_scratch/build-state" ./bin/lo build examples/training_cpu.lo --toolchain _scratch/native-runtime/distribution/toolchain.json --output ./bin/training_cpu
./bin/training_cpu run --format json
LO_BUILD_ROOT="$PWD/_scratch/build-state" ./bin/lo build examples/xor_cpu.lo --toolchain _scratch/native-runtime/distribution/toolchain.json --output ./bin/xor_cpu
./bin/xor_cpu run --format json
LO_BUILD_ROOT="$PWD/_scratch/build-state" ./bin/lo build examples/device_transfer.lo --toolchain _scratch/native-runtime/distribution/toolchain.json --output ./bin/device_transfer
./bin/device_transfer run --allow-device cuda-sim:0 --format json
LO_BUILD_ROOT="$PWD/_scratch/build-state" ./bin/lo build examples/count_letter.lo --toolchain _scratch/native-runtime/distribution/toolchain.json --output ./bin/count_letter
./bin/count_letter run --read-root examples
LO_BUILD_ROOT="$PWD/_scratch/build-state" ./bin/lo build examples/http_echo.lo --toolchain _scratch/native-runtime/distribution/toolchain.json --output ./bin/http_echo
./bin/http_echo serve --listen 0 --format json
make test-conformance
```

Run the unit suite with `make test </dev/null`. It requires `uv` with pytest 8.3.5 in its cache and no native preparation.
The [unit test workflow](.github/workflows/unit-tests.yml) runs `make lint` and `make test` for each pull request and each push to `master`.
It does not run the integration, Linux, or distribution tests. `make ci` runs them locally.

Before full CI, prepare the distributions with the [distribution guide](docs/compiler-distribution.md#construct-packages).
Then run `make ci </dev/null`.
CI uses the selected installed distribution for semantic reporter checks.
Set `SEMANTIC_COMPILER` and `SEMANTIC_TOOLCHAIN` when that distribution is outside the default package directory.

The conformance suite verifies static and runtime fixtures.
The catalog tests verify every current built-in operation.
The integration suite also tests built-in signatures, runtime values, evaluation order, error traces, and adapter authorization.
The server command runs until a stop signal.
`Ctrl+C` starts orderly shutdown.
The [adapter examples](docs/compiler-design.md#executable-adapter-examples) specify file grants, listen grants, and expected results.

Go 1.27.1 or later is necessary for frontend builds through `make build`.
Artifacts need no Go installation, Lo installation, source file, or repository checkout during execution.

Programs that use `File.open_paths` require `lsof` on the execution host.
Use `--target darwin/arm64` or `--target linux/arm64` to select the artifact target.
The build uses the host target when this option is absent.

Supply file, listen, and device grants when you execute the artifact.
Use the artifact's `metadata` command to inspect its source digest, runtime archive digest, target, and toolchain.
The default artifact backend is `software`.
For a Metal artifact, use the explicit build option:

```bash
make build-metal </dev/null
make build-native-runtime-metal </dev/null
./bin/lo-metal parse examples/training_metal.lo --format json
./bin/lo-metal check examples/training_metal.lo --format json
./bin/lo-metal inspect examples/training_metal.lo --format json
LO_BUILD_ROOT="$PWD/_scratch/build-state" ./bin/lo-metal build examples/training_metal.lo \
  --toolchain _scratch/native-runtime/distribution/toolchain.json \
  --device-backend metal --output ./bin/metal-training
./bin/metal-training run --allow-device metal:0 --format json
./bin/metal-training metadata
```

The pinned Apple toolchain is necessary to reproduce kernels after kernel source changes.
Unchanged kernels use the verified precompiled inputs in the repository.
Installed Metal compilation uses precompiled kernels.
Its target must be local `darwin/arm64`.
The [native Metal contract](docs/native-metal.md) specifies the toolchain, metadata, and validation commands.

The training example returns initial loss `2.46875` and final loss `0.00013215476064942777` after 200 updates.
The [training acceptance report](docs/metal-training.md) separates software acceptance from optional local Metal execution.

The compiler supplies `parse`, `check`, `inspect`, and `build`.
Applications execute through the produced program's `run` or `serve` command.
The [single-runtime plan](docs/single-runtime-plan.md) defines the Go frontend and single Rust application runtime.
The [native embedding guide](docs/native-embedding.md) defines compiled entry ownership and diagnostics.

## Core Idea

AI agents should not directly perform irreversible actions. Instead, an agent should emit a typed action graph:

![Lo agent execution flow](assets/agent-execution-flow.svg)

The goal is simple:

```text
Small enough for models to generate reliably.
Strict enough for runtimes to reject bad plans.
Explicit enough for humans to audit.
```

## Why Lo Exists

Python and shell are powerful, but too permissive for direct model-generated execution. An AI-generated Python script can hide arbitrary file access, network calls, subprocess execution, mutation, exception paths, dependency imports, and runtime-only failure modes.

Lo makes these things visible.

A verifier should be able to inspect a Lo program before execution and answer:

- What files may be read?
- What files may be written?
- What HTTP services may be started?
- What operations can fail?
- Which `Error.kind` values can appear?
- Which side effects require `commit`?
- Which adapter boundaries define `onError`?
- Which flows are pure?
- Which flows are effectful?

## Language Discipline

Lo has a small core:

```text
.new(...)       constructs values and adapters
|>              threads values through processors and flows
Match.new(...)  constructs reusable matching rules
Match.apply(...)  applies matching rules to a value
T!              represents fallible output
Error           represents recoverable failure
commit          activates side effects
onError         handles boundary failure
```

Lo v0.4 intentionally excludes:

- classes and inheritance
- mutable variables
- statement loops
- imperative `if / else`
- anonymous functions and lambdas
- user-visible exceptions
- `try`, `catch`, or `throw`
- implicit nullability
- modules or imports
- async syntax
- concurrency syntax
- shared mutable memory

These limits apply to v0.4.
The [planned features](specification.md#planned-features) identify later extensions.
The core stays small for AI generation, verification, and inspection.

## Choosing Between Scenarios

Build a matcher with `Match.new`, then pass data to it through `Match.apply`. The matcher stores ordered predicates and handlers. Construction calls zero predicates or handlers. Each application tests the predicates in order and calls only the first matching handler, or the required default handler.

### Build A Matcher And Pass It Data

This matcher chooses a delivery plan for a message. Its predicate and handlers receive the complete request record.

```lo
flow WantsFile(request: Record{destination: String, message: String}) -> Bool {
    return String.eq(request.destination, "file")
}

flow PlanFile(request: Record{destination: String, message: String}) -> Record{action: String, body: Bytes} {
    return Record.new(action: "write-file", body: Bytes.new(request.message))
}

flow PlanConsole(request: Record{destination: String, message: String}) -> Record{action: String, body: Bytes} {
    return Record.new(action: "print", body: Bytes.new(String.concat(request.message, "\n")))
}

delivery = Match.new(
    cases: List.new(Match.Case.new(WantsFile, PlanFile)),
    default: PlanConsole
)

request = Record.new(destination: "console", message: "Hello from Lo")
return request |> Match.apply(delivery)
```

The result is a plan with `action` equal to `"print"`. `Match.apply` calls `PlanConsole` for this request. Set `destination` to `"file"` to call `PlanFile`. Reuse `delivery` for later requests, or return it from a flow with type `Match<Record{destination: String, message: String}, Record{action: String, body: Bytes}>`.

A predicate is a pure flow that returns a plain Bool. All handlers take the same request type and share one result type, which can be fallible. A handler can read host state or construct a target for a later `commit`.

### Choose By Range Or Condition

A predicate can test an exact value, an interval, or any other pure condition. This matcher checks the distinction range before the passing score.

```lo
flow InDistinctionRange(score: Int) -> Bool {
    return Range.contains(Range.new(90, 100, true, true), score)
}

flow IsPassing(score: Int) -> Bool { return Math.gte(score, 60) }
flow Distinction(score: Int) -> String { return "distinction" }
flow Pass(score: Int) -> String { return "pass" }
flow TryAgain(score: Int) -> String { return "try again" }

grades = Match.new(
    cases: List.new(
        Match.Case.new(InDistinctionRange, Distinction),
        Match.Case.new(IsPassing, Pass)
    ),
    default: TryAgain
)
return 95 |> Match.apply(grades)
```

A score of `95` meets both predicates, so the first case returns `"distinction"`. A score of `75` returns `"pass"`. A score of `50` reaches the default.

### Read A File Only When Requested

The default handler returns empty bytes. The file handler makes a host read only when the request selects it.

```lo
flow WantsMessage(load: Bool) -> Bool { return load }

flow ReadMessage(load: Bool) -> Bytes! {
    return File.read(File.Path.new("_scratch/match-output/message.txt"))
}

flow EmptyMessage(load: Bool) -> Bytes! { return Bytes.new("") }

flow MessageMatcher() -> Match<Bool, Bytes!, Read> {
    return Match.new(
        cases: List.new(Match.Case.new(WantsMessage, ReadMessage)),
        default: EmptyMessage
    )
}

return false |> Match.apply(MessageMatcher())
```

With `false`, the program returns empty bytes with no file grant. Set the request to `true` and supply a read grant for the file directory to read the message. The `Read` qualifier records the possible host read. The compiler counts that effect at `Match.apply`, when the selected handler can run.

### Call A Different Flow In Each Branch

The matcher chooses a console line for the requested mode. The calling flow commits the line.

```lo
flow IsHelp(mode: String) -> Bool { return String.eq(mode, "help") }
flow IsVersion(mode: String) -> Bool { return String.eq(mode, "version") }

flow ShowHelp(mode: String) -> Console.Line! {
    return Console.Line.new("stdout", "Available modes: help, version", true)
}

flow ShowVersion(mode: String) -> Console.Line! {
    return Console.Line.new("stdout", "Example version 1.0", true)
}

flow ReportUnknownMode(mode: String) -> Console.Line! {
    return Console.Line.new("stderr", String.concat("Unknown mode: ", mode), true)
}

flow Run(mode: String) -> Program.Exit! {
    commands = Match.new(
        cases: List.new(Match.Case.new(IsHelp, ShowHelp), Match.Case.new(IsVersion, ShowVersion)),
        default: ReportUnknownMode
    )
    action = mode |> Match.apply(commands)
    commit action
    return Program.Exit.new(0, Bytes.new(""), Bytes.new(""))
}

return Run("help")
```

`Run("help")` prints the available modes. Try `Run("version")` for the version or `Run("print")` for the error message.

### Choose Between A File Write And Console Output

The matcher returns one delivery plan. The file handler puts a write target in the plan. The console handler supplies the bytes for standard output.

```lo
flow WantsFile(request: Record{save: Bool, message: String}) -> Bool { return request.save }

flow PlanFile(request: Record{save: Bool, message: String}) -> Record{writes: List<File.Write>, stdout: Bytes} {
    path = File.Path.new("_scratch/match-output/message.txt")
    target = File.Write.new(path, Bytes.new(request.message))
    return Record.new(writes: List.new(target), stdout: Bytes.new(""))
}

flow PlanConsole(request: Record{save: Bool, message: String}) -> Record{writes: List<File.Write>, stdout: Bytes} {
    return Record.new(writes: List.new(), stdout: Bytes.new(String.concat(request.message, "\n")))
}

flow WriteMessage(count: Int, target: File.Write) -> Int! {
    commit target
    return Math.add(count, 1)
}

flow Deliver(save: Bool, message: String) -> Program.Exit! {
    choices = Match.new(
        cases: List.new(Match.Case.new(WantsFile, PlanFile)),
        default: PlanConsole
    )
    delivery = Record.new(save: save, message: message) |> Match.apply(choices)
    written = Flow.fold(delivery.writes, 0, WriteMessage)
    return Program.Exit.new(0, delivery.stdout, Bytes.new(""))
}

return Deliver(false, "Hello from Lo")
```

`Flow.fold` commits a write target when the plan contains one. The program publishes the selected standard output when it exits.

Build and run with `false` to print `Hello from Lo`. To write `_scratch/match-output/message.txt`, change `false` to `true`, rebuild, and grant writes to the example directory. [Build and run the example](#build-and-run-the-examples)

```bash
mkdir -p _scratch/match-output
./selection run --write-root _scratch/match-output
```

### Build And Run The Examples

To try an example with an installed Lo compiler, save one block as `selection.lo`, then build and run it. Use the [developer build instructions](#build-and-validate) if you built the compiler from source.

```bash
lo check selection.lo
mkdir -p _scratch/build-state
LO_BUILD_ROOT="$PWD/_scratch/build-state" lo build selection.lo --output ./selection
./selection run
```

See the [Match rules](specification.md#11-match) for the full contract and the [side effects example](#example-explicit-side-effects) for how to choose an action and then activate it with `commit`.

## Example: HTTP Handler With Typed Failure

```lo
flow Calculate(request: HTTP.Request) -> HTTP.Response! {
    denominator = Int.new(0)
    result_value = Int.new(10) |> Math.div(denominator)
    return HTTP.Response.Text.new(
        status: Int.new(200),
        body: result_value |> Int.to_string()
    )
}

flow IsDivideByZero(error: Error) -> Bool {
    return String.eq(error.kind, "Math.DivideByZero")
}

flow BadDivisionRequest(error: Error) -> HTTP.Response {
    return HTTP.Response.Text.new(status: 400, body: "division by zero")
}

flow InternalError(error: Error) -> HTTP.Response {
    return HTTP.Response.Text.new(status: 500, body: "internal error")
}

flow CalculatorHttpError(error: Error) -> HTTP.Response {
    responses = Match.new(
        cases: List.new(Match.Case.new(IsDivideByZero, BadDivisionRequest)),
        default: InternalError
    )
    return error |> Match.apply(responses)
}

server = HTTP.Server.new(
    port: Int.new(8080),
    handler: Calculate,
    onError: CalculatorHttpError
)

commit server
```

This program makes several things explicit:

- the HTTP server is constructed before it is activated
- activation happens only through `commit`
- division is fallible because `Math.div(...) -> Int!`
- the handler returns `HTTP.Response!`
- the server requires an `onError` boundary handler
- divide-by-zero is handled as an `Error` value, not as a hidden exception

## Example: File Processing With Self-Handling Flow

```lo
flow IsMatchingScalar(target_scalar: Scalar) -> Bool {
    return Scalar.eq(target_scalar, Scalar.new("a"))
}

flow CountFallback(error: Error) -> Int {
    return Int.new(0)
}

flow CountLetterA(file_path: File.Path) -> Int onError CountFallback {
    file_text = file_path
        |> File.read()
        |> String.FromBytes.new()

    match_count = file_text
        |> List.filter(IsMatchingScalar)
        |> List.length()

    return match_count
}
```

This example demonstrates:

- file reads are fallible
- `String.FromBytes.new` decodes UTF-8 and returns `UTF8.InvalidBytes` on malformed input
- fallible values bubble automatically inside a self-handling flow
- the handler converts failure into a total `Int`
- list processing uses a named pure flow
- no hidden exceptions are visible to the program

## Example: Explicit Side Effects

```lo
flow IsSuccess(status: Int) -> Bool {
    return Math.eq(status, 200)
}

flow SuccessLog(status: Int) -> File.Path {
    return File.Path.new("/logs/success.log")
}

flow ErrorLog(status: Int) -> File.Path {
    return File.Path.new("/logs/error.log")
}

flow HandleStatus(status_code: Int, request_data: String) -> HTTP.Response onError StatusError {
    destinations = Match.new(
        cases: List.new(Match.Case.new(IsSuccess, SuccessLog)),
        default: ErrorLog
    )
    path = status_code |> Match.apply(destinations)
    target_action = File.Append.new(path, Bytes.new(request_data))
    commit target_action

    return HTTP.Response.Text.new(status: status_code, body: "Status processed")
}

flow StatusError(error: Error) -> HTTP.Response {
    return HTTP.Response.Text.new(status: 500, body: "status handling failed")
}
```

The matcher chooses the log path. The flow constructs an inert `File.Append` target for that path.
The commit statement writes its Bytes payload.
`receipt = commit target_action` also binds the `File.AppendReceipt` after activation success.

## Design Principles

1. **Explicit data over hidden behavior**  
   Values, processors, flows, adapters, errors, and commits are separate concepts.

2. **Construction is separate from activation**  
   `.new(...)` constructs values and adapters. `commit` activates side effects and activatable adapters.

3. **Named flows only**  
   Lo v0.4 does not support lambdas or anonymous functions.

4. **Errors are values**  
   Recoverable failures are represented as `Error`, not hidden host-language exceptions.

5. **Fallibility is typed**  
   `T!` means either a successful `T` or an `Error`.

6. **Boundaries are typed**  
   File, HTTP, and future tool adapters are explicit typed boundaries.

7. **Boundary handlers are mandatory**  
   Adapters that invoke user flows must require an `onError` handler.

8. **Side effects are explicit**  
   Effects happen only through evaluated `commit` statements.

9. **The syntax is small**  
   The language favors a compact, canonical surface that models can generate reliably.

10. **The graph is inspectable**  
    A Lo program should be inspectable before execution.

## Intended Use Cases

Lo is designed for AI-agent-generated workflows such as:

- file-processing jobs
- typed tool workflows
- HTTP handlers
- safe automation plans
- data transformation pipelines
- auditable agent actions
- policy-gated execution plans
- constrained internal automation

Example agent task:

```text
Read this uploaded CSV, validate rows, transform accepted records, write accepted rows to one file, write rejected rows to another file, and return a summary.
```

The agent should not execute arbitrary Python. It should generate a Lo program that can be checked, inspected, approved, and executed.

## CLI

The reference implementation has these commands:

```bash
lo parse examples/list_sum.lo
lo check examples/list_sum.lo
lo inspect examples/agent_file_workflow.lo
lo build examples/list_sum.lo --output ./bin/list_sum
./bin/list_sum run
lo build examples/http_division.lo --output ./bin/http_division
./bin/http_division serve --listen 8080
```

The most important command is:

```bash
lo inspect program.lo
```

The report includes flows, boundary reads, constructed targets, commit sites, error kinds, and capability requirements.
Each resource description identifies its source and invocation context.
The [inspection contract](docs/compiler-design.md#inspection-contract) defines the text and JSON formats.

Applications can parse declared flags with `CLI.parse` and write lines through committed `Console.Line` targets.
A final `Program.Exit` result selects the application status after output and resource cleanup.
The [CLI contract](docs/cli-runtime-design.md) defines text, JSON, quotas, and embedding behavior.

`Program.path` observes the actual executable or an explicitly injected native entry identity.
Committed `Lock.File` targets require exact host lock authority and retain their leases through application cleanup.
The [lock contract](docs/program-lock-design.md) defines identity checks, contention, and embedding ownership.

Run the [mode selection example](docs/examples/cli-cleanup-preview.lo) inside this repository:

```sh
LO_BUILD_ROOT="$PWD/_scratch/build-state" bin/lo build docs/examples/cli-cleanup-preview.lo --toolchain _scratch/native-runtime/distribution/toolchain.json --output ./bin/cli-cleanup-preview
./bin/cli-cleanup-preview run -- --help
./bin/cli-cleanup-preview run -- --dry-run
```

The example performs no cleanup.
The [mac-cleanup roadmap](docs/mac-cleanup-implementation-plan.md) records application implementation and acceptance.

## Repository Layout

```text
lo/
  README.md
  specification.md      language reference
  ISSUES.md             unresolved and recurring work
  ISSUES.archive.md     closed issue entries
  cmd/lo/               compiler command
  internal/             Go compiler frontend and native builder
  runtime/native/       Rust application runtime and native host sources
  runtime/metal/        Metal kernels and identities
  examples/             small complete programs
  docs/                 guides, contracts, plans, and evidence
  tests/                integration, corpus, and benchmark tests
  testdata/             conformance and semantic fixtures
  tools/                build, distribution, and qualification tools
  scripts/              measurement scripts
  experiments/          recorded design probes
  assets/               logo and diagrams
  site/                 landing page and its examples
  LICENSE
```

After a change to the landing page or its examples, run `make test-site`.
It compiles and runs each example and compares the source and output with the page.
After the change merges into `master`, the [publication workflow](.github/workflows/publish-site.yml) updates the [live page](https://tyemirov.net/Lo/).

## Implementation Roadmap

Milestones 1 through 5 are implemented.
The sections below record their scope.
F008 adds explicit transfers and device resource budgets.
P010, F009, F010, F011, and I001 own the planned NVIDIA route, arithmetic, deferred execution, mixed precision, and complete NVIDIA training acceptance.

### Milestone 1: Verifier MVP

The verifier can:

- parse `.lo` files
- validate the grammar
- resolve built-in constructors and processors
- type-check bindings and flows
- reject unresolved fallible values in total flows
- enforce mandatory `onError` handlers for adapter boundaries
- identify all `commit` targets
- report possible side effects
- report possible `Error.kind` values

Command:

```bash
lo check examples/list_sum.lo
```

### Milestone 2: Inspection Report

`lo inspect` provides static inspection for agent-generated programs.

Command:

```bash
lo inspect examples/agent_file_workflow.lo
```

The inspection report includes:

- pure graph nodes
- fallible graph nodes
- effectful flows
- commit targets
- adapter boundaries
- required permissions
- possible recoverable errors

### Milestone 3: Minimal Runtime

The native runtime executes pure expressions and File workflows.

Initial support:

- `String`
- `Int`
- `Bool`
- `List`
- `Record`
- `Match.Case.new`, `Match.new`, and `Match.apply`
- `Math`
- `List.filter`
- `List.map`
- `File.read`
- `String.FromBytes.new`
- `Error`
- `T!` bubbling
- self-handling flows

Command:

```bash
lo build examples/count_letter.lo --output ./bin/count_letter
./bin/count_letter run
```

### Milestone 4: Commit and HTTP

The runtime implements commit activation and HTTP services.

Initial support:

- `File.Append` and `File.Append.new`
- `File.Write` and `File.Write.new`
- `File.Remove` and `File.Remove.new`
- `File.WriteReceipt`, `File.AppendReceipt`, and `File.RemoveReceipt`
- `HTTP.ServerReceipt`
- `Bytes.new`
- `commit`
- `HTTP.Server.new`
- `HTTP.Request`
- `HTTP.Response` and `HTTP.Response.new`
- `HTTP.Headers.new` and `HTTP.Headers.values`
- adapter-level `onError`

Command:

```bash
lo build examples/http_division.lo --output ./bin/http_division
./bin/http_division serve
```

### Milestone 5: Native Compilation

The [native compilation plan](docs/native-compilation-plan.md) defines F001.
The historical F001 plan covers performance baselines, shared runtime contracts, Go generation, standalone artifacts, File workflows, and HTTP services.
Its acceptance criteria require semantic equivalence, qualified target execution, and measured performance.
F001 passed these criteria on both supported targets.

## Agent Profile

Lo should support a canonical agent-generation profile.

The agent profile should require:

- canonical formatting
- no alternate equivalent syntax
- explicit adapter construction
- explicit `commit`
- no hidden capabilities
- no implicit environment access
- static listing of all side effects
- static listing of fallible operations
- mandatory boundary `onError`
- verifier success before execution

The agent profile is the practical product surface:

```text
LLMs generate Lo Agent Profile.
Verifiers check Lo Core.
Runtimes execute approved action graphs.
```

## Security Model

Lo does not make AI agents safe by itself. Instead, it gives a runtime a smaller and more inspectable execution surface.

A secure Lo runtime should:

- deny execution unless parsing succeeds
- deny execution unless type checking succeeds
- deny execution unless all required permissions are approved
- deny execution of unknown adapters
- deny execution of unknown processors
- sandbox adapter implementations
- treat `commit` as the only side-effect activation point
- log all commit activations
- preserve structured error traces

## File Workflows

The [File adapter](specification.md#91-file-adapter) supports directory observations, open-file probes, and committed removal.

List callbacks cannot include host observations or commits, including transitive calls.
`Flow.fold` can include both under ordinary flow fallibility rules.
Matcher predicates are pure. A selected handler can read host state, and `Match.apply` carries that effect.
Activate a returned target with `commit` in the calling flow.
Self-handlers and adapter `onError` flows must be pure and total.
Device requirements have a separate summary.

Bound commits use `result = commit target`.
The catalog assigns each nominal target one success type.
File activation returns its operation-specific receipt after activation success and required resource release.
Server activation returns `HTTP.ServerReceipt` with the actual listener address and port after startup success.
Commit failure stops the current body without a result binding.

Nominal HTTP headers keep repeated byte values, with explicit lookup through `HTTP.Headers.values`.
The general `HTTP.Response.new` constructor accepts those headers.
Header and automatic trace behavior have focused validation.
Client source uses explicit `--http-allow METHOD,ORIGIN,ADDRESS` grants.
Combined client interpreter cases passed, including protocol and composition.
Matching focused native qualification passed.

Process constructors, inspection, nominal results, termination accessors, and bounded execution share one [Process contract](specification.md#95-process-adapter).
The selected Darwin 27 arm64 profile passed [native qualification](docs/evidence/process-host-native.json).
Process acceptance for Go generation passed all 24 interpreter and Go-generated cases.
Its CI checks and completion review passed.
The [compiler plan](docs/standalone-compiler-plan.md) records current LLVM qualification.

F024 adds immutable `Process.Context` values, controlled executable discovery, and per-executable cleanup scopes.
`Process.Context.current()` reads the environment and physical working directory captured once before evaluation.
Pure context changes keep their inputs unchanged. Execution authority remains in host policy.
`Process.Command.new(context, executable, arguments, stdin)` uses exact arguments and stdin bytes without a shell.

`Process.Command.with_timeout(command, timeout_ms)` selects a deadline within the host maximum.
`Process.Command.with_output(command, "forward")` sends bounded bytes through enabled Console sinks.
The [command policy](docs/process-command-policy.md) defines host options and confirmed output counts.

The default profile denies writes and network access. Optional scopes supply authority for selected mutation roots and Unix endpoints.
Registered exec chains keep the initial executable's scope.
Forked and spawned descendants remain denied unless the host selects the bounded [descendant profile](docs/process-descendant-ownership.md).
That profile retains ownership through complete cleanup and requires native Endpoint Security admission on Darwin.

The launcher clears the specified inherited Mach slots and keeps its fixed environment separate from child environment values.
The conditional work bound uses host parallelism and completed lifetime. It is not a hard CPU quota.

Configure `run` or `serve` with `--process-allow SHA256,ABSOLUTE_PATH`, `--process-launcher ABSOLUTE_PATH`, and `--process-read-root ABSOLUTE_PATH`.
The selected backend verifies the pinned launcher and registered command identities.
Cleanup scopes use `--process-write-root`, `--process-prune-root`, and `--process-unix-endpoint` with explicit JSON inputs.
These grants do not grant parent File access.
The [native admission limits](docs/adapter-design.md#selected-native-admission-limits) apply separately from pure constructor validation.
Without Process grants, ordinary execution remains available. Only attempted Process activation returns `runtime.process-unavailable`.
Configured Process policy on an unsupported backend fails session open before program evaluation.
Source inspection without host configuration also reports the execution profile as unavailable.

The [F024 evidence](docs/evidence/process-context-cleanup/checkpoint.json) records interpreter and native cleanup fixtures and stack validation results.
Package helpers and a local Docker-like protocol qualify the bounded profile, rather than installed package managers or Docker/buildx.
The [package-cache example](docs/examples/package-cache-cleanup.lo) uses context overrides, optional discovery, and sequential command activation.

One canonical session owns Process, participating File adapters, and shutdown for compiled program and server execution.
The native host uses `lo_context_close` to join retained work on the context owner thread.
The [native embedding guide](docs/native-embedding.md) defines compiled-entry ownership, diagnostics, and explicit trusted test-driver boundaries.
The [implementation evidence](docs/evidence/adapter-implementation-review.json) keeps earlier CI and injected execution results separate from current public acceptance.

The [Gateway log example](docs/examples/gateway-log-cleanup.lo) selects old logs, excludes observed open files, and skips changed candidates.
The [acceptance plan](docs/file-adapter-plan.md) records grants, failure progress, and compiled-program tests.

The [mac-cleanup plan](docs/mac-cleanup-plan.md) records application requirements and acceptance criteria.
The [full cleanup source](docs/examples/mac-cleanup.lo) contains the cleanup policy in Lo application code.
Its [application design](docs/mac-cleanup-script-design.md) describes the implemented flows and fixture boundaries.

The complete source passes type checking and focused native workflow acceptance.
The Metal-linked application CLI passed without GPU operations.
Final shared stack CI passed.
All work and fixtures obey the [Lo repository boundary](.mprlab/POLICY.md#lo-repository-boundary).

## Language Reference

The [documentation home](docs/README.md) connects the [philosophy](docs/philosophy.md), [syntax guide](docs/syntax.md), and [operation reference](docs/operations/README.md).
The [Lo Language Reference](specification.md) defines the implemented v0.4 language, adapter, training, device, and checkpoint contracts.
It includes a contents list, operation signatures, examples, and current backend limits.

- [File observations and activation](specification.md#91-file-adapter)
- [Process values, execution, and host policy](specification.md#95-process-adapter)
- [Sequential activation with Flow.fold](specification.md#88-sequential-flow-processor)
- [Dynamic traversal and host resource quotas](specification.md#89-dynamic-worklists-and-host-resource-quotas)
- [Quick start](specification.md#quick-start)
- [Autodiff and backpropagation](specification.md#245-reverse-mode-autodiff-and-backpropagation)
- [Parameters and gradients](specification.md#246-parameters-and-gradient-lifecycle)
- [SGD and AdamW](specification.md#247-sgd-and-adamw)
- [Complete SGD example](examples/training_sgd.lo)
- [Complete AdamW example](examples/training_adamw.lo)
- [CPU, Metal, and CUDA status](specification.md#backend-support)
- [Implementation audit of the reference](docs/language-reference-audit.md)

## Non-Goals

The current scope excludes:

- a workflow engine with every possible integration
- a visual programming system
- a distributed compute framework
- an ownership-language experiment
- a concurrency model
- a package ecosystem

These limits apply to the current implementation of a general-purpose language.
Lo programs and application documentation contain application names and policies.
The same operation contract applies across applications.

The goal is:

```text
Make AI-generated action plans typed, inspectable, and executable by a trusted runtime.
```

## Contributing

This project has a reference compiler and runtime for the implemented v0.4 language contract.

Useful contributions include:

- compiler and runtime improvements
- type checker validation
- conformance tests
- example Lo programs
- verifier report design
- adapter permission model design
- critique of the core semantics
- simplification proposals

Less useful contributions at this stage:

- syntax bikeshedding without implementation impact
- adding large language features
- adding operations or runtime semantics for one named application
- adding module systems or package management
- adding async or concurrency syntax

## License

Apache-2.0 is recommended for this project.
