# Lo Language Reference

Lo is a typed, general-purpose dataflow language for executable plans, file workflows, HTTP services, and tensor training.
This reference defines the implemented Lo v0.4 language contract.
CPU execution and the selected Metal backend support training.
Compiled executables use one Rust runtime for these language contracts.
The [reference audit](docs/language-reference-audit.md) records implementation evidence and its scope.
The [documentation home](docs/README.md) supplies the philosophy, syntax guide, and individual operation reference.

## Version and Scope

Lo v0.4 includes the core language and its implemented adapter, numeric, training, and device extensions.
This version update records existing behavior.
It adds no syntax or runtime operations.
The compiler and native runtime use this language contract.
Runtime ABI, checkpoint encoding, and compiler distribution identities follow their separate documented contracts.

Each language operation has types and behavior that apply across applications.
Application programs contain file selection, retention rules, command arguments, output formats, and exit policy.
Language operations and runtime semantics contain no rules for one named application.
Examples for named applications and their acceptance criteria stay outside this reference.
Proposed operations and syntax stay outside the implemented contract until the compiler and native runtime implement them.

| Implemented contract | Reference |
| --- | --- |
| Immutable values, exact structural records, named flows, pipes, and reusable matchers | Sections 4 through 17 |
| Typed failures, transitive effects, explicit commits, and activation result bindings | Sections 5, 12, 13, and 22 |
| File observations, nominal targets, receipts, and sequential activation | Sections 8.8, 9.1, and 23.6 |
| HTTP headers, responses, server receipts, and client actions | Sections 9.2 through 9.4 and 23.7 |
| Committed Console output, terminal results, and declared CLI options | Section 9.7 |
| Process commands, results, grants, and qualified host execution | Section 9.5 |
| Binary64 arithmetic, FP32 tensors, and shape checks | Sections 24.1 through 24.4 |
| First-order reverse-mode autodiff, Parameters, gradients, SGD, and AdamW | Sections 24.5 through 24.7 |
| Explicit CPU and Metal selection, device grants, and tensor transfers | Section 24.8 and [backend support](#backend-support) |
| Parameter checkpoints, optimizer checkpoints, and training-state transfers | Section 24.9 |

The [planned features](#planned-features) below are outside the implemented v0.4 contract.
Design documents and historical acceptance reports retain their stated scope and dates.

## Start Here

| Task | Read |
| --- | --- |
| Write a first program | [Quick start](#quick-start), [flows](#10-flow-definitions), and [pipes](#14-pipe-operator) |
| Train with gradients | [Training examples](#train-with-autodiff-sgd-and-adamw) and [backpropagation](#245-reverse-mode-autodiff-and-backpropagation) |
| Select tensor operations | [Tensor values](#242-tensor-values-and-shape-boundaries) and [operation signatures](#243-tensor-operation-set) |
| Update Parameters | [Gradient lifecycle](#246-parameters-and-gradient-lifecycle) and [SGD and AdamW](#247-sgd-and-adamw) |
| Handle failures | [Error handling](#12-error-handling) and [fallible values](#223-fallible-values) |
| Process observed files | [File adapter](#91-file-adapter) and [sequential activation](#88-sequential-flow-processor) |
| Use files or HTTP | [Adapters](#9-adapters), [activation](#236-file-and-server-activation), and [examples](#19-examples) |
| Review adapter implementation | [Shared adapter design](docs/adapter-design.md) and [implementation plan](docs/adapter-plan.md), with implementation status and remaining work |
| Select CPU or Metal | [Backend support](#backend-support) and [device resources](#248-device-resources-and-explicit-transfers) |
| Inspect implementation evidence | [Reference audit](docs/language-reference-audit.md) |

Numbered sections define the language contracts.
Their numbers also identify rules in the conformance fixtures.
Code blocks marked `lo` contain source code.
Blocks marked `text` show signature notation or source fragments with placeholders.
`T`, `R`, and `context...` in signature tables are notation, not user-defined type aliases.

## Quick Start

```lo
flow Double(value: Int) -> Int {
    return Math.mul(value, 2)
}

numbers = List.new(1, 2, 3)
return numbers |> List.map(Double) |> Math.sum()
```

The result is `12`.
Bindings are immutable.
`|>` supplies the left value as the first argument of the next call.
Named flows provide callbacks for list operations.

Build the CLI with `make build`.
Use `lo check` to verify a program before execution.
The repository examples provide complete input files:

```bash
make build
./bin/lo check examples/list_sum.lo
./bin/lo inspect examples/training_adamw.lo --format json
LO_BUILD_ROOT="$PWD/_scratch/build-state" ./bin/lo build examples/training_adamw.lo --toolchain _scratch/native-runtime/distribution/toolchain.json --output ./bin/training_adamw
./bin/training_adamw run --format json
```

## Train With Autodiff, SGD, and AdamW

Both optimizers use the same loss flow, backpropagation, and gradient schema.
Both return a new state after each update.

| Contract | SGD | AdamW |
| --- | --- | --- |
| Config | Positive learning rate | Positive learning rate and epsilon, two beta values, nonnegative weight decay |
| Update | Subtract `learning_rate * gradient` | Use first and second moments, bias correction, and separate weight decay |
| Retained state | Parameters, step count, config | SGD fields plus moments and beta powers |
| Momentum | None | Gradient moments controlled by `beta1` and `beta2` |
| Weight decay | None | Applies to every Parameter field |
| Complete source | [SGD](examples/training_sgd.lo) | [AdamW](examples/training_adamw.lo) |

These examples use the same initial value, target, and 100 updates.
Their learning rates differ, so these results are examples rather than an optimizer benchmark.

### SGD Example

The [SGD example](examples/training_sgd.lo) uses a learning rate of `0.05`.
Its loss decreases from `9` to approximately `6.34122e-9`.
Its original Parameter remains `0`, and its trained Parameter is approximately `2.9999204`.

```bash
./bin/lo check examples/training_sgd.lo
LO_BUILD_ROOT="$PWD/_scratch/build-state" ./bin/lo build examples/training_sgd.lo --toolchain _scratch/native-runtime/distribution/toolchain.json --output ./bin/training_sgd
./bin/training_sgd run --format json
./bin/lo build examples/training_sgd.lo --output ./bin/training-sgd
./bin/training-sgd run --format json
```

SGD applies `p_next = p - learning_rate * gradient` with the FP32 operation order in section 24.7.
It has no momentum or weight decay.
The complete program is:

```lo
// CPU training with reverse-mode autodiff and 100 SGD updates.

flow Loss(target: Tensor<FP32>, values: Record{x: Tensor<FP32>}) -> Tensor<FP32>! {
  residual = Tensor.sub(values.x, target)
  squared = Tensor.mul(residual, residual)
  return Tensor.mean(squared, List.new(0))
}

flow Counter(index: Int) -> Record{value: Int, next_state: Int} {
  return Record.new(value: index, next_state: Math.add(index, 1))
}

flow TrainStep(target: Tensor<FP32>, state: Optimizer.SGD.State<Record{x: Tensor<FP32>}>, index: Int) -> Optimizer.SGD.State<Record{x: Tensor<FP32>}>! {
  values = Parameters.values(state.parameters)
  differentiated = Autodiff.grad(values, target, Loss)
  gradients = Gradients.new(state.parameters, differentiated.gradients)
  return Optimizer.SGD.step(state, gradients)
}

flow Main() -> Record{initial_loss: Float, final_loss: Float, steps: Int, original: Tensor<FP32>, trained: Tensor<FP32>}! {
  target = Tensor.new(List.new(3.0), List.new(1))
  x = Tensor.new(List.new(0.0), List.new(1))
  parameters = Parameters.new(Record.new(x: x))
  config = Optimizer.SGD.Config.new(learning_rate: 0.05)
  initial_state = Optimizer.SGD.State.new(parameters, config)
  initial_values = Parameters.values(initial_state.parameters)
  initial_loss = Loss(target, initial_values) |> Tensor.to_float()
  steps = List.unfold(0, 100, Counter)
  final_state = List.fold(steps, initial_state, target, TrainStep)
  final_values = Parameters.values(final_state.parameters)
  final_loss = Loss(target, final_values) |> Tensor.to_float()
  original_values = Parameters.values(initial_state.parameters)
  return Record.new(
    initial_loss: initial_loss, final_loss: final_loss,
    steps: final_state.step, original: original_values.x, trained: final_values.x
  )
}

return Main()
```

### AdamW Example

The [AdamW example](examples/training_adamw.lo) trains one tensor toward the target value `3`.
It executes 100 updates with a learning rate of `0.1` and weight decay of `0.01`.
The loss decreases from `9` to approximately `0.00217853`.
The original Parameter remains `0`, and the trained Parameter is approximately `2.9533253`.

The training sequence is:

1. Construct tensors, Parameters, and the initial optimizer state.
2. Obtain the current tensor record with `Parameters.values(state.parameters)`.
3. Evaluate the loss and backpropagation with `Autodiff.grad(values, target, Loss)`.
4. Validate the returned gradient record with `Gradients.new(state.parameters, differentiated.gradients)`.
5. Calculate the next state with `Optimizer.AdamW.step(state, gradients)`.
6. Supply the returned state to the next update through `List.fold`.

Each update calculates gradients from the current Parameters.
AdamW keeps its moments and step count in the returned immutable state.
No training operation requires `commit`.

### Loss and Backpropagation

The loss in this example is:

```lo
flow Loss(target: Tensor<FP32>, values: Record{x: Tensor<FP32>}) -> Tensor<FP32>! {
  residual = Tensor.sub(values.x, target)
  squared = Tensor.mul(residual, residual)
  return Tensor.mean(squared, List.new(0))
}
```

`values` contains the selected inputs for differentiation.
`target` is explicit context and receives no gradient.
The mean removes axis `0`, so the loss has rank zero.
A tensor with shape `[1]` has rank one and is not a valid loss output.

Backpropagation transfers the derivative of the loss through the executed tensor operations in reverse dependency order.
For this loss, the gradient of `x` is `2 * (x - target)`.
At the initial value `0`, the gradient is `-6`.
`Autodiff.grad` returns both the forward loss in `value` and the derivative record in `gradients`.

The loss flow uses a restricted set of operations.
Float arithmetic is also outside this set.
Construct tensors and optimizer state outside this flow.
Keep device transfers and host observations outside this flow.
The checker rejects matcher operations, list callbacks, nested differentiation, and optimizer operations inside the loss graph.
[Section 24.5](#245-reverse-mode-autodiff-and-backpropagation) defines the complete restrictions and derivative rules.

### Complete AdamW Program

```lo
// CPU training with reverse-mode autodiff and 100 AdamW updates.

flow Loss(target: Tensor<FP32>, values: Record{x: Tensor<FP32>}) -> Tensor<FP32>! {
  residual = Tensor.sub(values.x, target)
  squared = Tensor.mul(residual, residual)
  return Tensor.mean(squared, List.new(0))
}

flow Counter(index: Int) -> Record{value: Int, next_state: Int} {
  return Record.new(value: index, next_state: Math.add(index, 1))
}

flow TrainStep(target: Tensor<FP32>, state: Optimizer.AdamW.State<Record{x: Tensor<FP32>}>, index: Int) -> Optimizer.AdamW.State<Record{x: Tensor<FP32>}>! {
  values = Parameters.values(state.parameters)
  differentiated = Autodiff.grad(values, target, Loss)
  gradients = Gradients.new(state.parameters, differentiated.gradients)
  return Optimizer.AdamW.step(state, gradients)
}

flow Main() -> Record{initial_loss: Float, final_loss: Float, steps: Int, original: Tensor<FP32>, trained: Tensor<FP32>}! {
  target = Tensor.new(List.new(3.0), List.new(1))
  x = Tensor.new(List.new(0.0), List.new(1))
  parameters = Parameters.new(Record.new(x: x))
  config = Optimizer.AdamW.Config.new(
    learning_rate: 0.1, beta1: 0.9, beta2: 0.999,
    epsilon: 1e-8, weight_decay: 0.01
  )
  initial_state = Optimizer.AdamW.State.new(parameters, config)
  initial_values = Parameters.values(initial_state.parameters)
  initial_loss = Loss(target, initial_values) |> Tensor.to_float()
  steps = List.unfold(0, 100, Counter)
  final_state = List.fold(steps, initial_state, target, TrainStep)
  final_values = Parameters.values(final_state.parameters)
  final_loss = Loss(target, final_values) |> Tensor.to_float()
  original_values = Parameters.values(initial_state.parameters)
  return Record.new(
    initial_loss: initial_loss, final_loss: final_loss,
    steps: final_state.step, original: original_values.x, trained: final_values.x
  )
}

return Main()
```

`Optimizer.AdamW.Config.new` requires all five fields.
There are no implicit defaults.
The config converts each Float field to FP32 before validation.
The optimizer applies weight decay separately from the gradient moments.
[Section 24.7](#247-sgd-and-adamw) specifies the arithmetic order and config limits.

For a native executable, use the same source:

```bash
./bin/lo build examples/training_adamw.lo --output ./bin/training-adamw
./bin/training-adamw run --format json
```

For a larger model, see the [XOR tutorial](docs/xor-neural-network.md), [CPU network](examples/training_cpu.lo), and [Metal network](examples/training_metal.lo).

## Backend Support

| Location | Transfers | Tensor arithmetic, autodiff, SGD, AdamW |
| --- | --- | --- |
| `cpu` | CPU construction and explicit transfers | Supported by software native artifacts |
| `metal:0` | Supported by the Metal build | Supported by explicitly selected Metal artifacts |
| `cuda-sim:0` | Software simulation | Unsupported. Operations produce `Device.UnsupportedOperation` |
| `cuda:0` | Unavailable | Unavailable. Authorized access produces `Device.Unavailable` |

Device grants control access separately from backend support.
The standard software build cannot execute Metal operations.
[Device resources](#248-device-resources-and-explicit-transfers) defines grants, explicit downloads, and resource limits.
The [native Metal contract](docs/native-metal.md) defines build selection.

## Planned Features

This section records future work, not normative v0.4 behavior.
A selected design or issue does not establish implementation support.

| Planned feature | Design or issue |
| --- | --- |
| NVIDIA tensor arithmetic and kernels | P010, F009, and the [training design](docs/training-extension-design.md#nvidia-backend-contract) |
| Deferred device execution and complete NVIDIA training acceptance | F010 and I001 |
| Mixed-precision training | F011 |
| Modules, explicit visibility, user-defined records, tagged variants, generics, and packages | P006 and F018 through F021 |
| Application library modules, formatter, test runner, editor integration, and debugging tools | F022 and F023 |

The [language evolution plan](docs/standalone-compiler-plan.md#language-evolution) defines the application language sequence.
Built-in parameterized types and exact structural records already belong to v0.4.
User-defined generic declarations and named record declarations are planned.
Recursion, closures, concurrency syntax, and foreign-function access need separate proposals.
Multiple compute devices, distributed training, sparse tensors, convolution, attention, and higher-order derivatives are deferred.

## Contents

- [1. Purpose](#1-purpose)
- [2. Design Principles](#2-design-principles)
- [3. Non-Goals for v0.4](#3-non-goals-for-v04)
- [4. Core Semantic Categories](#4-core-semantic-categories)
- [5. Execution Model](#5-execution-model)
- [6. Type System](#6-type-system)
- [7. Constructors](#7-constructors)
- [8. Processors](#8-processors)
- [9. Adapters](#9-adapters)
- [9.5 Process Adapter](#95-process-adapter)
- [10. Flow Definitions](#10-flow-definitions)
- [11. Match](#11-match)
- [12. Error Handling](#12-error-handling)
- [13. Statements](#13-statements)
- [14. Pipe Operator](#14-pipe-operator)
- [15. Type Checking Rules](#15-type-checking-rules)
- [16. Operational Semantics for HTTP](#16-operational-semantics-for-http)
- [17. Surface Grammar](#17-surface-grammar)
- [18. Built-in Operation Index](#18-built-in-operation-index)
- [19. Examples](#19-examples)
- [20. Conformance Matrix](#20-conformance-matrix)
- [21. Summary](#21-summary)
- [22. Verifier Contract Details](#22-verifier-contract-details)
- [23. Runtime Contracts](#23-runtime-contracts)
- [24. Numeric and Training Contracts](#24-numeric-and-training-contracts)
- [24.1 Binary64 Arithmetic](#241-binary64-arithmetic)
- [24.2 Tensor Values and Shape Boundaries](#242-tensor-values-and-shape-boundaries)
- [24.3 Tensor Operation Set](#243-tensor-operation-set)
- [24.4 Resource and Diagnostic Contracts](#244-resource-and-diagnostic-contracts)
- [24.5 Reverse-mode Autodiff and Backpropagation](#245-reverse-mode-autodiff-and-backpropagation)
- [24.6 Parameters and Gradient Lifecycle](#246-parameters-and-gradient-lifecycle)
- [24.7 SGD and AdamW](#247-sgd-and-adamw)
- [24.8 Device Resources and Explicit Transfers](#248-device-resources-and-explicit-transfers)

## 1. Purpose

Lo is a typed declarative dataflow language for transformation pipelines, file workflows, HTTP services, and tensor training.

The language is built around a simple discipline:

1. construct values and adapters with .new(...),
2. transform values through pure processors and named flows,
3. represent fallibility explicitly in the type system, and
4. activate side effects and activatable adapters explicitly with commit.

Lo is graph-first. A program describes data dependencies, branching, fallibility, and boundary activation. It does not describe imperative step-by-step control flow.

---

## 2. Design Principles

Lo follows these principles.

1. Explicit data over hidden behavior. Values, processors, flows, adapters, errors, and commits are separate concepts.
2. Construction is separate from activation. .new(...) constructs. commit activates only side effects and activatable adapters.
3. Named flows only. Lo does not support lambdas or anonymous functions in v0.4.
4. `List<T>` represents general-purpose sequences. `Tensor<FP32>` represents dense numeric arrays. Laziness is a runtime concern.
5. Pragmatic standard library. Common arithmetic and aggregate operations belong in Math. Users should not be forced to express routine math through folds.
6. Typed boundaries. The language exposes domain-oriented adapters such as File and HTTP, not generic IO.
7. Readable pipeline syntax. Lo uses |> as first-argument threading syntax.
8. Errors are values. Fallibility is explicit in the type system and can bubble or be resolved at declared handler boundaries.
9. Boundary handlers are mandatory. Adapters that invoke flows must require an onError handler so uncaught errors are always translated at the boundary.
10. Constructors are uniform. Any operation that constructs a value uses .new(...).

---

## 3. Non-Goals for v0.4

The following are out of scope in v0.4:

1. Classes and inheritance.
2. Mutable variables.
3. Imperative if / else statements.
4. Loops as statements.
5. Anonymous functions or lambdas.
6. User-visible generic fallibility containers such as Result<T>.
7. Modules, imports, or packages.
8. Union types beyond the built-in fallible type modifier !.
9. Cyclic graphs.
10. Concurrency syntax.
11. User-visible exception syntax such as throw, try, or catch.
12. A Unit type.
13. Expression-level onError operators.

---

## 4. Core Semantic Categories

Lo has five core semantic categories.

### 4.1 Values

Immutable typed data such as strings, integers, records, maps, lists, ranges, HTTP requests, HTTP responses, and errors.

### 4.2 Processors

Pure operations that transform input values into output values.

Examples:

* `String.concat`
* `Math.add`
* `List.filter`
* `Range.contains`

### 4.3 Flows

Named reusable graph templates.

A flow may be:

* total, if it returns T,
* fallible, if it returns T!, or
* self-handling, if it returns T onError ErrorHandler.

A flow may also be:

* pure, if it has no direct or indirect host observations or commit activation, or
* effectful, if it reads external state or activates a target.

Host observations and commit activation have separate summaries.
Only commit activation requires a fallible output or a self-handler.

Only pure named flows may be passed to pure data processors.

### 4.4 Adapters and Effects

Adapters model typed boundaries to the external world.

Examples:

* `File.Path`
* `File.Entry`
* `File.Directory`
* `File.Scan`
* `File.System.Usage`
* `Host.Invocation`
* `Console.Line`
* `Lock.File`
* `HTTP.Server`

Some adapter operations produce committable targets.

Examples:

* `File.Append.new(...) -> File.Append`
* `HTTP.Server.new(...) -> HTTP.Server`

A committable target is activated only by commit.

### 4.5 Errors and Fallibility

Runtime failure is represented explicitly by:

* the built-in nominal composite type Error, and
* the built-in postfix fallible type modifier !.

T! means either a successful T or an Error.

Examples:

* Int!
* String!
* HTTP.Response!

Lo does not expose a user-visible generic Result<T> type in v0.4.

An implementation may lower T! to an internal tagged result representation, but
that representation is not part of the surface language or public type system.
Recoverable operational failures must be represented as Error values. They must
not be exposed to Lo programs as hidden host-language exceptions.

Fatal host panics are outside the recoverable Error model and are reserved for:

1. implementation bugs in the lexer, parser, compiler, type checker, or runtime,
2. violated runtime invariants after successful type checking, and
3. unrecoverable host failures such as process termination or memory corruption.

---

## 5. Execution Model

### 5.1 Pure Expressions

Pure expressions do not require `commit`.
Each binding initializer executes when execution reaches that binding, even if no later expression uses its value.
Section 23.3 defines the evaluation order.

Examples:

* `String.new(...)`
* `Record.new(...)`
* `List.new(...)`
* `Range.new(...)`
* `Match.Case.new(...)`
* `Match.new(...)`
* `Match.apply(...)` with a pure matcher

Applying a read-qualified matcher has a read effect.

### 5.2 Commit

commit is the only activation keyword in Lo.

A commit statement activates a previously bound committable target.

A committable target may be:

1. a nominal File target: `File.Write`, `File.Append`, or `File.Remove`, or
2. an HTTP target: `HTTP.Server` or `HTTP.Client.Request`, or
3. a `Process.Command` target, under the selected host execution profile, or
4. a `Console.Line` target, with an enabled host output sink, or
5. a `Lock.File` target, under exact host lock authority.

Examples:

```text
write_action = File.Append.new(file_path, Bytes.new(content_string))
receipt = commit write_action
target_server = HTTP.Server.new(port: Int.new(8080), handler: HelloHandler, onError: HelloError)
commit target_server
```

Each evaluated commit statement makes one activation attempt.
The bound form publishes the catalog-defined success type after the operation releases its required resources.
Failure stops the current body without a result binding.
A top-level failure aborts execution before later statements.
| Target | Activation success type |
| --- | --- |
| `File.Write` | `File.WriteReceipt` |
| `File.Append` | `File.AppendReceipt` |
| `File.Remove` | `File.RemoveReceipt` |
| `File.Tree.Remove` | `File.RemoveReceipt` |
| `HTTP.Server` | `HTTP.ServerReceipt` |
| `HTTP.Client.Request` | `HTTP.Response` |
| `Process.Command` | `Process.Result`, under the selected host execution profile |

Receipt copies do not repeat activation.
A repeated commit of the same target makes another activation attempt.

### 5.3 Fallible Execution and Bubbling

If an expression has type T!, then it may produce either a successful T or an Error.

If a fallible expression yields an Error, then downstream dependent nodes are not evaluated. The error bubbles outward to the nearest enclosing flow handler boundary.

When an error bubbles across a flow boundary, the runtime appends a trace frame to the error.

### 5.4 Top-Level Execution

A source file may contain:

* top-level bindings,
* top-level flow definitions,
* top-level commit statements, and
* zero or one top-level return statement.

Top-level commit statements are executed in source order after binding resolution.
If a top-level return statement is present, it must be the final top-level
statement. It is evaluated after any preceding top-level commit statements have
completed successfully.

A top-level return may produce either T or T!.

If a top-level return produces an uncaught Error, the host runtime reports it using an implementation-defined diagnostic format.

### 5.5 Commit Failure in v0.4

Statement-level commit failure participates in the same bubbling model inside flows.

Rules:

1. inside a fallible flow, failed commit produces Error and bubbles,
2. inside a self-handling flow, failed commit produces Error and is handled by the flow’s declared onError handler,
3. inside a plain total flow, commit is not allowed,
4. at top level, failed commit aborts activation.

This means any flow that uses commit must declare either -> T! or -> T onError ErrorHandler in v0.4.

### 5.6 Deterministic Evaluation and Host Runtime Constraints

CPU tensor execution uses the `cpu-fp32-strict` numeric profile.
Identical inputs produce identical numeric bits under the operation order in section 24.3.
Execution strategy cannot change arithmetic order, failures, or effects.

Lo values are immutable after construction. A binding names a value or a
committable target; it does not introduce mutable storage.

The runtime may evaluate pure graph nodes eagerly, lazily, incrementally, or in
parallel, provided the observable result is identical to an evaluation that
respects data dependencies and the rules in this specification. Evaluation
strategy must keep host observations, selected branches, commit order, and Error bubbling.

Side effects occur only through evaluated commit statements. Each evaluated
commit statement activates its target exactly once. Reusing the same bound
nominal target in multiple commit statements is allowed only as
multiple explicit activations, one per evaluated commit statement.

Top-level commit statements execute in source order after top-level binding and
flow definition resolution. Inside a flow, commit statements execute in source
order along the evaluated path of that flow body. If an unresolved Error bubbles
before a later commit statement is reached, that later commit statement is not
evaluated.

Ownership, borrowing, reference counting, tracing garbage collection, OS
threads, green threads, channels, locks, and scheduler policy are host
implementation concerns in v0.4. They are not user-visible language constructs.
An implementation may use such mechanisms internally only if observable Lo
semantics remain unchanged.

v0.4 exposes no shared mutable memory, thread creation, channel creation,
async/await syntax, lock syntax, concurrency annotations, or scheduler controls.

### 5.7 Binding and Value Passing

Tensor storage sharing preserves all prior values.
Storage identity and host pointers are not observable.

A binding introduces an immutable name for the value produced by its expression.

A binding does not allocate user-visible mutable storage. A bound name is not a
variable cell, pointer, reference, address, or assignable location.

When a flow is invoked, each parameter is initialized as an immutable binding to
the corresponding argument value. Passing an argument to a flow uses value
semantics. The callee cannot mutate, rebind, invalidate, consume, retain, or
observe the caller's binding.

Implementations may represent values using copying, structural sharing,
reference counting, tracing garbage collection, borrowing, host pointers, or
other implementation techniques. These choices must not be observable by a
Lo program.

Lo has no address-of operation, dereference operation, pointer identity
operation, move operation, borrow operation, destructor, finalizer, or aliasing
primitive in v0.4.

Two bindings may name equal values, but there is no operation that asks whether
they refer to the same host object or storage location.

Composite values such as `List<T>`, `Map<K, V>`, Record{...}, `Range<T>`, Error, and
boundary values are immutable after construction. Passing such a value to a flow
or processor does not copy it semantically and does not transfer ownership.

Committable targets such as `File.Write`, `File.Append`, `File.Remove`, and `HTTP.Server` are first-class immutable
activation descriptions. Passing them around does not activate them. Only commit
activates them, and each evaluated commit statement activates its target exactly
once.

---

## 6. Type System

### 6.1 Atomic Types

The atomic built-in types are:

* `Scalar`
* `String`
* `Bytes`
* `Int`
* `Float`
* `Bool`
* `Null`

Scalar denotes a single Unicode scalar value.

Int denotes a signed mathematical integer. A v0.4 implementation may choose a
bounded host representation internally, but arithmetic semantics are defined in
terms of mathematical integers. Recoverable numeric domain failures are listed
in section 18.3.

Float denotes a finite IEEE 754 binary64 value.
Section 24.1 specifies arithmetic, comparison, and explicit conversion.
FP32 is a dtype marker accepted only in `Tensor<FP32>`.
FP32 has no standalone values or constructor.

Bool has exactly two values, true and false.

Null is its own atomic type. The null literal is spelled null and has type Null.
Other types do not inherit from Null.
Null is not an implicit inhabitant of another type.
This includes scalar, collection, adapter, action, and activation result types.

The type name Null is not a value expression. Passing either the null literal or
an unresolved identifier named Null where another type is required is a type
error.

### 6.2 Fallible Types

If T is a type, then T! is the corresponding fallible type.

Examples:

* Int!
* Bytes!
* HTTP.Response!

T! is the only built-in user-visible representation of fallibility.

### 6.3 Composite Types

The composite types are:

* `List<T>`
* `Map<K, V>`
* `Record{ field_name: FieldType, ... }`
* `Range<T>`
* `Match.Case<T, R>` and `Match.Case<T, R, Read>`
* `Match<T, R>` and `Match<T, R, Read>`
* `Tensor<FP32>`
* `Device`
* `Parameters<R>`
* `Gradients<R>`
* `Optimizer.SGD.Config`
* `Optimizer.AdamW.Config`
* `Optimizer.SGD.State<R>`
* `Optimizer.AdamW.State<R>`
* `Error`

Error is a built-in nominal composite type with required fields. It is not structurally interchangeable with Record.

Record{ ... } is an exact structural record type in v0.4. A value assigned to an
expected Record{ ... } type must provide every declared field exactly once with
the declared type. It must not omit required fields, add extra fields, or fill a
field with null unless that field is explicitly declared as Null. The bare type
Record denotes an implementation-facing record value of any exact record shape;
portable v0.4 programs may project only fields known from an exact
Record{ ... } type or from a built-in boundary type.

The equality-comparable types in v0.4 are Scalar, String, Int, Bool, and Null.
The ordered-comparable types in v0.4 are Scalar, String, and Int. Bytes, Float,
records, maps, lists, ranges, Error, and boundary types are not comparable
except through explicit comparison processors.
Float comparison processors do not make Float a valid map key or range endpoint.
`Tensor<FP32>` and Device have no equality or ordering operations.
Parameters, gradients, optimizer configs, and optimizer states also have no equality or ordering operations.
Their `R` argument requires a nonempty exact record of `Tensor<FP32>` fields.

`Match.Case<T, R>` and `Match<T, R>` are immutable nominal values for reusable selection.
`T` is the request type and `R` is the handler result type, including an explicit fallible type when required.
The optional `Read` qualifier records a possible host observation by a handler.
These types have no equality, ordering, or projected fields.
Their construction and application rules are in section 11.1.

### 6.4 Boundary Types

The initial boundary-oriented built-in types are:

* `File.Path`
* `File.Entry`
* `File.Directory`
* `File.Scan`
* `File.Tree`
* `File.System.Usage`
* `Host.Invocation`
* `Console.Line`
* `Console.Receipt`
* `Lock.File`
* `Lock.Lease`
* `Program.Exit`
* `CLI.Options`
* `JSON.Value`
* `HTTP.Request`
* `HTTP.Response`
* `HTTP.Server`
* `File.Write`
* `File.Append`
* `File.Remove`
* `File.Tree.Remove`
* `File.WriteReceipt`
* `File.AppendReceipt`
* `File.RemoveReceipt`
* `HTTP.ServerReceipt`
* `HTTP.Headers`
* `HTTP.URL`
* `HTTP.Method`
* `HTTP.Client.Request`
* `Process.Context`
* `Process.Executable`
* `Process.Command`
* `Process.Result`
* `Process.Termination`

`Process.Result` and `Process.Termination` are nominal runtime types supplied by trusted host activation.
Neither type has a Lo constructor.
These are first-class language types, but their host-language representation is implementation-defined.

### 6.5 String Model

String is semantically an ordered finite sequence of Scalar values.

Where a processor expects `List<Scalar>`, a String value is valid input. A list of scalars can be explicitly converted back into a String using String.FromScalars.new(scalar_list).

This means the following is valid:

```text
match_count = file_text |> List.filter(IsMatchingScalar) |> List.length()
```

provided IsMatchingScalar has signature (Scalar) -> Bool.

String remains a distinct surface type so that text-specific operations remain explicit.

String.length(value) -> Int returns the number of Unicode scalar values.

### 6.6 List Model

`List<T>` is the general-purpose sequence type.
`Tensor<FP32>` is a separate immutable numeric array with dtype, shape, and device metadata.

The language does not expose a separate sequence type. Laziness, streaming, and incremental realization are runtime concerns.

A runtime may evaluate list-producing expressions lazily, incrementally, or eagerly, provided observable semantics do not change.

### 6.7 Error Model

Error is a built-in nominal composite value with the following required fields:

* `kind: String`
* `message: String`
* `input: Record`
* `trace: List<Record{ flow: String, operation: String, input: Record }>`
* `flow_progress: List<Record>`

Notes:

1. input describes the immediate input that caused the failure.
2. trace accumulates flow and operation context as the error bubbles outward.
3. Error.new(kind: ..., message: ..., input: ...) constructs an error with empty trace and fold progress metadata.
4. Error.kind values are stable strings. Implementations may add more specific
   kind strings, but must preserve the minimum required kind strings listed in
   section 18.3 for the corresponding recoverable failures.

---

## 7. Constructors

Lo favors .new(...) for construction.

### 7.1 Built-in Constructors

This list contains the core constructors.
[Section 18.1](#181-constructors) includes tensor, device, and training constructors.

* `Scalar.new(value)`
* `String.new(value)`
* `Bytes.new(value: String) -> Bytes`
* `Int.new(value)`
* `Float.new(value)`
* `Bool.new(value)`
* `List.new(value_one, value_two, ...)`
* `Map.new(entry_one, entry_two, ...)`
* `Record.new(field_one: value_one, field_two: value_two, ...)`
* `Range.new(start: ..., end: ..., include_start: ..., include_end: ...)`
* `Match.Case.new(predicate: ..., handler: ...)`
* `Match.new(cases: ..., default: ...)`
* `File.Path.new(path)`
* `HTTP.Server.new(port: ..., handler: ..., onError: ...)`
* `HTTP.Response.Text.new(status: ..., body: ...)`
* `HTTP.Response.Bytes.new(status: ..., body: ...)`
* `Error.new(kind: ..., message: ..., input: ...)`
* `String.FromBytes.new(bytes: Bytes) -> String!`
* `String.FromScalars.new(scalar_list)`

### 7.2 Constructor Rules

1. List.new requires elements of one unified type.
2. Map.new requires each entry to have exact type Record{ key: K, value: V }
   for one unified equality-comparable key type K and one unified value type V.
   Map.new() is valid only when an expected `Map<K, V>` type is available from
   context.
3. Record.new produces an exact structural record type from the field names and
   values supplied to the constructor. It does not create optional fields.
4. Range.new(...) requires ordered-comparable endpoints of the same type. It is
   total and may construct an empty range.
5. Scalar.new requires input that resolves to exactly one Unicode scalar value.
6. HTTP.Server.new(...) constructs a server instance but does not start it. It requires a mandatory onError flow.
7. Any operation that constructs a value must use .new(...) in v0.4.

---

## 8. Processors

Processors are pure.

### 8.1 String Processors

* `String.concat(value_one, value_two, ...) -> String`
* `String.upper(value) -> String`
* `String.lower(value) -> String`
* `String.length(value) -> Int`
* `String.eq(left_value, right_value) -> Bool`
* `String.format(template: String, fields: Record) -> String!`

Section 8.10 defines exact text boundaries, splitting, whitespace, and comparison.

### 8.2 Scalar Processors

* `Scalar.eq(left_value, right_value) -> Bool`

### 8.3 Conversion Processors

* `Int.to_string(value) -> String`
* `Int.to_float(value: Int) -> Float!`
* `Float.to_int(value: Float) -> Int`
* `Float.to_string(value: Float) -> String`
* `Int.parse(text: String) -> Int!`
* `Float.format_fixed(value: Float, places: Int) -> String!`

### 8.4 Math Processors

Lo includes a pragmatic Math namespace.

All Math processors in v0.4 operate on Int operands or `List<Int>` inputs.

* `Math.add(left_value, right_value) -> Int`
* `Math.sub(left_value, right_value) -> Int`
* `Math.mul(left_value, right_value) -> Int`
* `Math.div(left_value, right_value) -> Int!`
* `Math.mod(left_value, right_value) -> Int!`
* `Math.lt(left_value, right_value) -> Bool`
* `Math.lte(left_value, right_value) -> Bool`
* `Math.gt(left_value, right_value) -> Bool`
* `Math.gte(left_value, right_value) -> Bool`
* `Math.eq(left_value, right_value) -> Bool`
* `Math.sum(number_list) -> Int`
* `Math.product(number_list) -> Int`
* `Math.min(number_list) -> Int!`
* `Math.max(number_list) -> Int!`

Section 24.1 defines Float arithmetic with explicit Float operands.
Section 24.3 defines CPU tensor arithmetic.

### 8.5 Range Processors

* `Range.contains(target_range, target_value) -> Bool`
* `Range.is_empty(target_range) -> Bool`

A `Range<T>` is an immutable value with four semantic components: start, end, include_start, and include_end.

### 8.6 Record and Map Processors

* `Map.has_key(target_map, target_key) -> Bool`
* `Map.get(target_map, target_key) -> ValueType!`
* `Record.merge(left_record, right_record) -> Record`

Map.get returns Error when the requested key is not present. Missing keys are
not represented as null. Use Map.has_key when a flow needs a total presence
check before attempting a fallible lookup.

Record.merge returns an exact record containing every field from left_record and
right_record. If both records contain the same field name, the right_record field
is used in the result. The signature is written as Record because the exact
result shape is computed by the type checker from the input shapes.

### 8.7 List Processors

List processors accept pure named flow references, not anonymous functions.

The target list is always the first argument. The flow reference is always the final argument. Zero or more explicit bound context arguments may appear between them.

Examples of surface forms:

* `List.map(target_list, FlowName)`
* `List.map(target_list, context_data, FlowName)`
* `List.filter(target_list, context_a, context_b, FlowName)`

If extra context arguments are supplied, the referenced flow must accept them first and the list element last.

Type rules:

* `List.map(target_list, FlowName) -> List<MappedType> where FlowName: (ElementType) -> MappedType`
* `List.map(target_list, context_one, ..., context_n, FlowName) -> List<MappedType> where FlowName: (ContextOneType, ..., ContextNType, ElementType) -> MappedType`
* `List.map(...) -> List<MappedType>! when the referenced flow is fallible and returns MappedType!`
* `List.filter(target_list, FlowName) -> List<ElementType> where FlowName: (ElementType) -> Bool`
* `List.filter(target_list, context_one, ..., context_n, FlowName) -> List<ElementType> where FlowName: (ContextOneType, ..., ContextNType, ElementType) -> Bool`
* `List.filter(...) -> List<ElementType>! when the referenced flow is fallible and returns Bool!`
* `List.fold(target_list, initial_state, FlowName) -> AccumulatorType where FlowName: (AccumulatorType, ElementType) -> AccumulatorType`
* `List.fold(target_list, initial_state, context_one, ..., context_n, FlowName) -> AccumulatorType where FlowName: (ContextOneType, ..., ContextNType, AccumulatorType, ElementType) -> AccumulatorType`
* `List.fold(...) -> AccumulatorType! when the referenced flow is fallible and returns AccumulatorType!`
* `List.flat_map(target_list, FlowName) -> List<MappedType> where FlowName: (ElementType) -> List<MappedType>`
* `List.flat_map(target_list, context_one, ..., context_n, FlowName) -> List<MappedType> where FlowName: (ContextOneType, ..., ContextNType, ElementType) -> List<MappedType>`
* `List.flat_map(...) -> List<MappedType>! when the referenced flow is fallible and returns List<MappedType>!`
* `List.length(target_list) -> Int`
* `List.unfold(seed_value, iteration_count, FlowName) -> List<ElementType> where FlowName: (StateType) -> Record{ value: ElementType, next_state: StateType }`
* `List.unfold(seed_value, iteration_count, context_one, ..., context_n, FlowName) -> List<ElementType> where FlowName: (ContextOneType, ..., ContextNType, StateType) -> Record{ value: ElementType, next_state: StateType }`
* `List.unfold(...) -> List<ElementType>! when the referenced flow is fallible and returns Record{ value: ElementType, next_state: StateType }!`

List operators receive explicit context arguments before the callback reference.

Because String is semantically compatible with `List<Scalar>`, these processors may also operate on strings.

Section 8.10 defines indexed lookup, slicing, and stable sorting with two callback operands.

### 8.8 Sequential Flow Processor

`Flow.fold(items, initial_state, context..., Step)` applies a named flow to each item in order.
`Step` receives `context..., state, item` and returns the next state.
The operation returns the initial state for an empty list.
It also accepts strings as sequences of scalars.

The signature follows `List.fold`, including its context and type rules.
The result is fallible when the callback is fallible.
This callback can read external state and activate commits.
List callbacks cannot include either behavior.
Transitive commit activation requires a fallible or self-handling enclosing flow.
Pure callbacks cannot hide observations or commits inside a fold.
Matcher handlers must be free of commit activation, including activation inside a fold.

An unhandled callback failure stops the remaining iterations.
A self-handler can return an explicit skip state and permit continuation.
Lo error traces identify the fold operation.
Automatic callback input fields summarize the index, element, and state types without their payloads.
Explicit progress records keep the actual completed accumulator and next index.
Recoverable callback failures carry these records in `Error.flow_progress`.
Each failing fold prepends its reserved progress record to that error.
Nested records appear from outermost to innermost, including records with equal contents.
Host diagnostics retain the same fold prefixes, plus any in-flight `removal_progress`.
Each progress record has `operation`, `total_count`, `completed_count`, `next_index`, and `state`.
A callback's successful commit does not imply that the callback itself completed.

`Error.flow_progress` defaults to an empty list.
A pure handler that returns the original error keeps its progress metadata.
A fresh `Error.new` clears that metadata.
A handled fold does not add stale progress to a later unrelated error.

The records use already reserved snapshots without retained tensor storage or executable authority.
Progress state remains explicit program data under its ordinary snapshot rules.
Automatic trace argument summaries do not change that state.
Error JSON omits `flow_progress` when the list is empty.
A nonempty list serializes as typed records.
CLI diagnostics also expose recoverable carrier records in top-level `flow_progress`.

If a value budget rejects an Error or failed fallible value, the host diagnostic keeps its reserved progress records.
The records keep their outer-to-inner order.
The host limit does not publish the rejected value.
This preservation reuses reserved snapshots.

### 8.9 Dynamic Worklists And Host Resource Quotas

`Flow.worklist(items, initial_state, context..., Step)` visits an ordered list and items that the callback discovers.
`Step` receives `context..., state, item`.
It returns exactly `Record{state: S, items: List<T>, stop: Bool}`, or that record with a fallible output.
`T` and `S` match the initial item and state types.
The state type `S` cannot itself be fallible.
If `S` is a record, its fields can contain fallible values.

Context parameters keep their declared types, including fallible types.
The processor returns the final state, with fallibility determined by the callback.

An empty initial list returns the initial state without a callback invocation.

Each successful callback replaces the state.
Its returned items precede pending items in their supplied order.
This rule gives depth-first order when each item supplies its children.
A true `stop` discards all pending and newly returned items.
The runtime does not invoke callbacks for discarded items.

Flow-cycle checks remain unchanged.
The callback has the same observation, activation, and purity rules as `Flow.fold`.

A callback failure stops traversal and keeps the last completed state.
Its progress record contains `operation: "Flow.worklist"`, `completed_count`, `pending_count`, and an authority-free `state` snapshot.
Before callback completion, `pending_count` includes the current item.
After completion, admission failure includes newly discovered items in that count.
Early stop sets the count to zero.

Recoverable failures expose progress through `Error.flow_progress`.
Terminal host diagnostics preserve the same confirmed progress.

Pending items retain their value graphs, tensor allocations, and file observations.
Consumed items release these references after the callback completes.
A state or result that retains the same resources keeps them alive.
A directory observation closes when no retained value requires its private observation handle.
A later observation receives a new private handle, even for the same directory identity.
An old entry cannot acquire authority from that new observation.

Snapshots retain public data without private file handles or tensor allocations.

The worklist grows dynamically and has no fixed item-count maximum.
The host configures the following resource quotas for each run or request.
Zero disables each listed resource quota.

| CLI option | Default | Resource |
| --- | --- | --- |
| `--max-value-bytes` | `16777216` | Expanded weight of one value. |
| `--max-live-bytes` | `67108864` | Live value weight and worklist slots. |
| `--max-data-bytes` | `0` | Cumulative weight of newly charged values and progress snapshots. |
| `--max-list-items` | `0` | Items in one list, JSON array, or JSON object. |
| `--max-json-depth` | `256` | Nested JSON containers during JSON or checkpoint decoding. |
| `--max-file-entries` | `0` | Entries enumerated or selected by one file operation. |
| `--max-file-directories` | `128` | Simultaneously retained directory observations. |

`--max-steps` remains a positive work budget with a default of `1000000`.
Cancellation remains terminal.
Exhausted resource quotas produce `runtime.limit` and preserve confirmed progress.
Logical counter overflow also produces `runtime.limit` when resource quotas are disabled.
A cleanup failure remains terminal and is reported through the execution boundary.

Live value weight is logical accounting, not a process-memory measurement.
Each distinct charged immutable value contributes its expanded weight while its scope retains it.
A separately charged child can contribute weight in addition to its container.
Repeated aliases of the same charged value do not add weight.
A pending item without its own charge receives a retention charge for its expanded weight.

Each pending item also reserves 16 logical bytes for its queue slot and pin receipt.
Each new progress snapshot replaces the previous diagnostic reservation.
A completed callback releases temporary values before the next callback.
A long scan can process cumulative data beyond its live-value quota.
Tensor storage and adapter transport retain their separate documented limits.

The native ABI uses the options structure in the [runtime contract](docs/native-runtime-contract.md).

### 8.10 Pure Value Boundaries

The [value processor contract](docs/value-processors.md) defines 26 additional pure processors.
It specifies text, bytes, indexed collections, stable sorting, lexical paths, globs, and command display.
Those processors use current resource quotas and have no host authority.
Application flows own chunking, duplicate removal, typed equality, and other composition.

### 8.11 JSON Values And Text Formatting

The [JSON and formatting contract](docs/json-values-and-formatting.md) defines twelve pure operations.
`JSON.Value` is an immutable nominal type without projected fields or host authority.
Its kinds are `null`, `bool`, `number`, `string`, `array`, and `object`.

| Operation | Recoverable errors |
| --- | --- |
| `JSON.decode(data: Bytes) -> JSON.Value!` | `JSON.InvalidData` |
| `JSON.get(value: JSON.Value, key: String) -> JSON.Value!` | `JSON.TypeMismatch`, `JSON.FieldAbsent` |
| `JSON.at(value: JSON.Value, index: Int) -> JSON.Value!` | `JSON.TypeMismatch`, `JSON.InvalidIndex` |
| `JSON.string(value: JSON.Value) -> String!` | `JSON.TypeMismatch` |
| `JSON.bool(value: JSON.Value) -> Bool!` | `JSON.TypeMismatch` |
| `JSON.int(value: JSON.Value) -> Int!` | `JSON.TypeMismatch`, `JSON.InvalidNumber` |
| `JSON.float(value: JSON.Value) -> Float!` | `JSON.TypeMismatch`, `JSON.InvalidNumber` |
| `JSON.kind(value: JSON.Value) -> String` | None |
| `JSON.length(value: JSON.Value) -> Int!` | `JSON.TypeMismatch` |
| `Int.parse(text: String) -> Int!` | `Int.InvalidText` |
| `Float.format_fixed(value: Float, places: Int) -> String!` | `Numeric.InvalidPrecision` |
| `String.format(template: String, fields: Record) -> String!` | `String.InvalidFormat` |

JSON decoding accepts exactly one document with strict UTF-8, paired surrogate escapes, and unique decoded object keys.
It rejects a byte-order mark, comments, trailing commas, raw string controls, and trailing content.
The JSON and checkpoint operations share this strict parser.
Checkpoint decoding retains exact schema validation and canonical-byte comparison.

Numbers retain their exact source tokens until extraction.
`JSON.int` accepts only integer tokens without a fraction or exponent.
`JSON.float` rounds to the nearest binary64 value with ties to even.
Nonfinite results and nonzero values rounded to zero produce `JSON.InvalidNumber`.
Finite subnormals and signed zero remain valid.

Object lookup uses exact decoded keys without normalization or case conversion.
Array indexes start at zero and must be nonnegative.
Kind validation precedes field, index, or number validation.
`JSON.length` accepts arrays and objects only.

The default depth limit is 256 nested containers. Zero disables that limit.
A scalar root has depth zero. An array or object root has depth one.

Parsing, output, snapshots, and release do not require a recursive call stack.
Subvalue extraction must account for all retained data.
Node weights, temporary storage, item counts, work, and cancellation obey the detailed resource contract.

`Int.parse` accepts `[+-]?[0-9]+`, including leading zeros, and normalizes integer zero.
It rejects whitespace, separators, prefixes, and Unicode digits.
The integer-bit limit remains terminal.

`Float.format_fixed` accepts precision 0 through 1000 and uses decimal rounding with ties to even.
It formats the actual binary64 value without an exponent or group separator.
The output keeps the sign of zero, including a negative value rounded to zero.

`String.format` requires a concrete record of total String, Int, Float, or Bool fields.
This constraint does not introduce a source generic declaration.
Named placeholders support escaped braces, Int grouping, and a minimum Unicode scalar width with spaces on the left.
The detailed contract defines the complete grammar and width bounds.
Missing fields, invalid syntax, and unsupported grouping produce `String.InvalidFormat`.
A valid excessive width produces a terminal resource failure before allocation.

---

## 9. Adapters

Adapters define typed boundaries to the external world.
This section describes the implemented contract.
The shared purity rules and bound commits apply to the nominal File targets below.
Server activation also returns `HTTP.ServerReceipt`.
The [adapter design](docs/adapter-design.md) records shared domain contracts and the qualified Process profile.

HTTP headers, client actions, and automatic trace summaries have compiled-program qualification.
Independent source review closed the current findings.

### 9.1 File Adapter

| Operation | Result |
| --- | --- |
| `File.Path.new(file_path: String)` | `File.Path` |
| `File.Path.eq(left_operand: File.Path, right_operand: File.Path)` | `Bool` |
| `File.read(file_path: File.Path)` | `Bytes!` |
| `File.list(root: File.Path)` | `List<File.Entry>!` |
| `File.directory(root: File.Path)` | `File.Directory!` |
| `File.scan(root: File.Path)` | `File.Scan!` |
| `File.Directory.refresh(directory: File.Directory)` | `File.Directory!` |
| `File.Directory.scan(directory: File.Directory)` | `File.Scan!` |
| `File.Directory.entry(directory: File.Directory, name: String)` | `File.Entry!` |
| `File.Directory.child(directory: File.Directory, entry: File.Entry)` | `File.Directory!` |
| `File.Entry.observe(entry: File.Entry)` | `List<File.Entry>!` |
| `File.Tree.snapshot(parent: File.Directory, root: File.Entry, context..., Descend)` | `File.Tree!` |
| `File.System.usage(root: File.Path)` | `File.System.Usage!` |
| `File.open_paths(root: File.Path)` | `List<File.Path>!` |
| `File.Remove.new(entries: List<File.Entry>)` | `File.Remove!` |
| `File.Remove.checked(entries, context..., Eligible)` | `File.Remove!` |
| `File.Tree.Remove.checked(expected: File.Tree, context..., Eligible)` | `File.Tree.Remove!` |
| `File.Append.new(file_path: File.Path, file_content: Bytes)` | `File.Append` |
| `File.Write.new(file_path: File.Path, file_content: Bytes)` | `File.Write` |

`File` has no `IO` parent type.
Boundary reads return values directly.
Target construction performs no file access.
Only `commit` activates a target.
Write and append require Bytes, with explicit `Bytes.new` for text.
Path equality compares text without normalization or access.
A matcher can accept a File.Path request and use `File.Path.eq` in a predicate.

`File.list` returns sorted direct children without recursion or content reads.
Each immutable `File.Entry` exposes these projections:

| Field | Type | Meaning |
| --- | --- | --- |
| `path` | `File.Path` | Absolute lexical path. |
| `name` | `String` | Direct-child basename. |
| `kind` | `String` | `regular`, `directory`, `symlink`, or `other`. |
| `size_bytes` | `Int` | Observed logical size. |
| `device` | `Int` | Native filesystem device identifier. |
| `inode` | `Int` | Native inode identifier on that device. |
| `allocated_bytes` | `Int` | Nonnegative native block count multiplied by 512. |
| `modified_unix_ns` | `Int` | Modification time since the Unix epoch, in nanoseconds. |
| `link_count` | `Int` | Observed filesystem link count. |
| `owner_uid` | `Int` | Observed owner UID. |
| `accessed_unix_ns` | `Int` | Last access time in Unix nanoseconds. |
| `changed_unix_ns` | `Int` | Last inode metadata-change time in Unix nanoseconds. |

Each entry contains fields from one native metadata result.
Property access is pure and does not repeat the observation.
Allocation arithmetic uses the full Lo integer range.
Allocated bytes remain distinct from logical size and removal receipts.

Timestamps use the signed 64-bit Unix-nanosecond range, including negative values.
The change timestamp is not creation time.
UIDs use the inclusive range `0..4294967295`.

Entries have opaque session and directory provenance, with no public constructor or checkpoint representation.
Copies and List processors preserve provenance.
JSON exposes only the public fields and cannot restore authority.
Host resource quotas in section 8.9 control entry counts and simultaneously retained directory observations.
Repeated observations reuse an open directory slot until its last private reference is released.

`--list-root` and `--remove-root` authorize one exact directory and its immediate children.
`--open-files-root` separately authorizes a recursive open-file probe rooted at that exact directory.
Read and write grants do not imply these grants.
Exact grant paths reject symlink traversal and replacement-directory authority.
A grant for an absent directory stays inert if the directory appears later.
An absent granted directory produces `File.DirectoryAbsent` from listing.

`File.directory` observes that exact root and returns `path`, `owner_uid`, `accessed_unix_ns`, `modified_unix_ns`, and `changed_unix_ns`.
It also exposes `device`, `inode`, and `allocated_bytes` from that same observation.
`File.scan` returns a `File.Scan` with `directory: File.Directory`, `entries: List<File.Entry>`, and `vanished_names: List<String>`.
Both operations require `--list-root` or an exact root match under `--observe-tree-root`.
A parent or read grant does not authorize another path-based root observation.

`--observe-tree-root` supplies retained descendant observation authority.
`--remove-tree-root` supplies separate descendant removal authority.
Neither grant implies the other. Existing exact grants retain their meanings.

`File.Directory.child` requires recursive authority and an entry from that retained parent.
It rejects symlink traversal, mismatched parents, foreign sessions, and released observations.
Path-based operations cannot use a recursive grant to access descendant path text.

`File.Directory.refresh` returns current metadata after retained identity checks.
`File.Directory.scan` uses the same entries and vanished-name contract as `File.scan`.
`File.Directory.entry` observes one valid basename and reports `File.EntryAbsent` for absence.
`File.Entry.observe` returns one fresh entry, or an empty list only when the entry is absent.
All five retained operations are host observations.

Retained descendants share their acquisition root lease and retain ancestor identity witnesses.
The runtime checks these witnesses before and after observation callbacks.
A replaced retained directory or ancestor produces `File.DirectoryChanged`.
Exact grant checks also reject replaced ancestors, including ancestors of an absent root.
The [retained observation contract](docs/file-descendant-observations.md) defines authority, bounded descriptors, and failure behavior.

Directory and scan values have no public constructors, equality, ordering, or checkpoint representation.
A directory observation cannot become a removal selection.

A scan records an enumerated basename in `vanished_names` only when its metadata lookup reports `ENOENT`.
It returns no report after another discovery error or an invalid UTF-8 name.
Entries and vanished names are disjoint collections, each sorted in Unicode scalar order.
A configured file-entry quota counts every enumerated name, including vanished names, during enumeration.
Strict `File.list` continues to fail when an enumerated child disappears.
The [observation contract](docs/file-observation-extension-design.md#scan-reports-and-disappearance) defines scan limits and failure boundaries.

`File.System.usage` measures the volume through an existing directory under exact listing authority.
It returns immutable `total_bytes`, `used_bytes`, and `free_bytes` fields of type `Int`.
The calculations use `f_blocks * f_frsize`, `(f_blocks - f_bfree) * f_frsize`, and `f_bavail * f_frsize`, respectively.
`free_bytes` means space available to an ordinary caller.
Reserved space can make used space plus available space less than total space.

Each call obtains a fresh measurement and verifies the directory identity before completion.
The runtime rejects zero fragment size and inconsistent block counts.
Multiplication uses the full Lo integer range.
The operation grants no descendant access or removal authority.
The [filesystem observation contract](docs/file-system-observations.md) defines metadata, arithmetic, errors, and trusted provider behavior.

`File.open_paths` runs a fixed `lsof -Fn +D .` probe from a retained directory descriptor.
It returns sorted distinct paths, with no claim that the files remain open or closed.
It accepts exit status 0 or 1 only with empty stripped standard error and valid process, descriptor, and name records.
It rejects backslashes and control characters in name payloads because the line-framed format is ambiguous for those filenames.
Each stream is bounded to 8 MiB.
The configured file-entry quota also applies to the distinct result paths.
Invalid output or launch failure produces `File.OpenFilesFailed`.
Output overflow, work limits, and cancellation remain host failures.

`File.Remove.new` accepts regular entries from one session and one observed directory.
It rejects duplicate basenames, foreign observations, and other file kinds.
Hardlinks are valid, including selected names with the same native identity.
An empty typed list constructs a valid empty `File.Remove`.
Commit authorizes and revalidates the whole batch before mutation, then revalidates each entry immediately before removal.
It compares identity, size, modification time, and file kind.
A failed batch stops its suffix and preserves confirmed progress.

`File.Remove.checked` captures the same selection with immutable contexts and a named removal guard.
Its guard has signature `Eligible(context..., original: File.Entry, current: File.Entry) -> Bool`.
The guard must be total and pure, including all transitive calls.
Construction invokes no guard and performs no filesystem access, including for empty or unused targets.
The verifier rejects invalid signatures and effects before execution.

During commit, the host performs the mandatory comparisons before each guard invocation.
The guard receives the fixed original entry and a new current observation.
It runs once per reached entry during preflight and once immediately before each reached removal.
False produces `File.EntryChanged` with the fixed condition `predicate-false` and the current progress stage.
A successful nonempty batch invokes the guard twice per entry.
An empty batch invokes it zero times.

The base `3 * N` steps cover both metadata lookups and removal attempts.
New observation values and ordinary guard execution receive separate value and execution charges.
Lo flows select owner, timestamp, and link-count rules explicitly.
The final metadata check and removal remain separate native operations.

`File.Tree.snapshot` observes a directory tree through a retained parent and its observed root entry.
The parent must retain recursive observation authority.
`Descend(context..., entry: File.Entry) -> Bool` must be pure and total.
It runs for directories only, including the root.
A rejected directory remains a row, but its descendants do not.
Any rejection sets `complete` to false, including rejection of an empty directory.

`File.Tree` exposes `entries: List<Record{relative: String, entry: File.Entry}>` and `complete: Bool`.
The rows use preorder traversal with ascending sibling names and root relative name `.`.
Each row contains metadata without host authority.
The private tree shares one acquisition lease and retains identity witnesses.
Iterative traversal uses bounded temporary descriptors and charges the whole snapshot against file-entry, work, value, and live-resource limits.
It never follows a symlink.

`File.Tree.Remove.checked` captures a complete expected tree, immutable contexts, and an eligibility flow.
Its signature is `Eligible(context..., row: Record{relative: String, entry: File.Entry}) -> Bool`.
The flow must be pure and total.
Construction performs no observation, callback invocation, or mutation.
An incomplete tree or missing private observation produces `File.InvalidSelection`.

Activation requires `File.remove_tree` authority through a separate recursive removal grant.
The grant's complete identity witnesses must form an identity-equal prefix of the selected root's witnesses.
This permits the acquisition-root grant or a narrower selected-root grant.
An exact removal grant cannot authorize tree removal.
Foreign sessions, released leases, missing authority, and replaced grant ancestors produce terminal failures.

Complete preflight compares topology, private identity, and all public metadata except directory access time.
It checks protected resources and invokes eligibility for every reached fresh row before any mutation.
A false predicate produces `File.EntryChanged` with condition `predicate-false`.
The runtime does not invoke eligibility after mutation starts.
Removal uses postorder with ascending sibling names and the root last.
Each step rechecks the selected row, ancestors, and approved remaining names.

Each successful unlink immediately increases the confirmed count and logical-byte total.
Postchecks update only approved parent fields and selected hardlink counts and change times.
They require unchanged identities, exact remaining names, and the expected hardlink count decrement.
The approved public snapshot remains immutable.
After the final root unlink, the runtime does not reopen that removed grant root.

Tree failures retain `total_count`, `completed_count`, `completed_bytes`, `failed_index`, `failed_relative`, and `stage` in progress evidence.
Indexes address the original preorder rows.
Stages are `preflight`, `remove`, `postcheck`, and `finalize`.
A failure without one row uses index `-1` and an empty relative name.
Recoverable messages also state the confirmed counts, approved logical bytes, and failure stage.
Existing terminal failure and compound cleanup rules remain applicable.

Snapshot, preflight, checks, and unlink remain separate native operations.
Concurrent writers can change entries between these operations or during metadata updates caused by removal.
The runtime stops at a detected mismatch or failed operation and reports the confirmed prefix.
It does not promise atomic deletion, rollback, or detection of every concurrent change.
The [tree contract](docs/file-tree-removal.md) specifies exact metadata updates, failures, and resource ownership.

| Lo error kind | Condition |
| --- | --- |
| `File.DirectoryAbsent` | Granted listing directory is absent. |
| `File.DirectoryFailed` | A directory observation fails, or a selected child is not a directory. |
| `File.DirectoryChanged` | A retained directory or ancestor identity changed. |
| `File.EntryAbsent` | A strict retained entry lookup finds no entry. |
| `File.System.UsageFailed` | A volume measurement fails or returns invalid native block counts. |
| `File.ListFailed` | Discovery cannot obtain complete metadata. |
| `File.InvalidName` | A directory entry has an invalid UTF-8 name, or a supplied basename is invalid. |
| `File.OpenFilesFailed` | The probe cannot supply a valid observation. |
| `File.InvalidSelection` | Removal construction receives an invalid selection. |
| `File.EntryChanged` | A selected entry changed or disappeared before removal. |
| `File.RemoveFailed` | Another metadata or removal failure occurs. |

Each nominal target has one receipt type:

| Target | Success type | Exact public fields |
| --- | --- | --- |
| `File.Write` | `File.WriteReceipt` | `path: File.Path`, `bytes_written: Int` |
| `File.Append` | `File.AppendReceipt` | `path: File.Path`, `bytes_written: Int` |
| `File.Remove` | `File.RemoveReceipt` | `total_count: Int`, `completed_count: Int`, `observed_bytes: Int` |
| `File.Tree.Remove` | `File.RemoveReceipt` | `total_count: Int`, `completed_count: Int`, `observed_bytes: Int` |

Receipt values have no public constructors.
After removal success, the total and completed counts are equal.
`observed_bytes` sums original selected `size_bytes` values, including tree directory and symlink rows.
It does not measure reclaimed storage.
Write and append failures keep confirmed byte counts without a bound receipt.
Operation success includes necessary resource release.
Retained root leases remain live while reachable values or pending work require them.
A later cleanup failure keeps confirmed progress.

The [File design](docs/file-adapter-design.md) specifies limits, progress records, and concurrency boundaries.
Pure flows select entries from immutable observations.
`Flow.fold` can commit singleton removal targets and carry explicit application state.
Application flows select which failures to report, propagate, or count as skips.
An absent directory and an empty observation remain distinct under the File error contract.

### 9.2 HTTP Adapter

| Operation | Result |
| --- | --- |
| `HTTP.Headers.new(entries: List<Record{name: String, value: Bytes}>)` | `HTTP.Headers!` |
| `HTTP.Headers.values(headers: HTTP.Headers, name: String)` | `List<Bytes>!` |
| `HTTP.Response.new(status: Int, headers: HTTP.Headers, body: Bytes)` | `HTTP.Response` |
| `HTTP.Response.Text.new(status: Int, body: String)` | `HTTP.Response` |
| `HTTP.Response.Bytes.new(status: Int, body: Bytes)` | `HTTP.Response` |
| `HTTP.Server.new(port: Int, handler: FlowName, onError: FlowName)` | `HTTP.Server` |

`HTTP.Headers` keeps repeated values as Bytes.
The constructor validates ASCII token names and converts names to lowercase.
It sorts distinct names lexically and keeps the supplied order for repeated values.
Values can contain opaque bytes and horizontal tabs.
Other control bytes and DEL are invalid.

The `entries` projection returns the canonical `List<Record{name: String, value: Bytes}>`.
Lookup validates its name and compares without case sensitivity.
An absent valid name returns an empty typed list.
Invalid names or values produce `HTTP.InvalidHeaders`.
No implicit map conversion or comma joining occurs.
Diagnostic snapshots of nominal headers keep names and replace value payloads with empty Bytes.

The general response constructor is total and performs no network access.
The Text convenience constructor explicitly encodes its body as UTF-8.
The Bytes convenience constructor keeps its supplied bytes.
Both convenience constructors use empty nominal headers.
All constructors use the same `HTTP.Response` representation.
The server validates response status and body constraints at emission.

The request handler must have signature `(HTTP.Request) -> HTTP.Response` or `(HTTP.Request) -> HTTP.Response!`.
Its declared signature controls ordinary failure propagation.

onError must reference a pure total named flow with signature:

* `(Error) -> HTTP.Response`

onError is mandatory. It guarantees that uncaught handler errors and ordinary request-processing boundary errors are translated at the adapter boundary.

Server activation returns `HTTP.ServerReceipt` after listener startup success.
Its exact public fields are `address: String` and `port: Int`.
The port identifies the actual listener, including a port selected from `0`.
The receipt has no public constructor and does not control server lifetime.
The host session owns server shutdown.

### 9.3 HTTP Request and Response Shape

HTTP.Request is a structured semantic value with at least these fields:

* `method: String`
* `path: String`
* `headers: HTTP.Headers`
* `body: Bytes`

HTTP.Response is a structured semantic value with at least these fields:

* `status: Int`
* `headers: HTTP.Headers`
* `body: Bytes`

The adapter is responsible for parsing incoming bytes into HTTP.Request and serializing HTTP.Response back to bytes.

The listed HTTP.Request and HTTP.Response fields are always present. Portable
v0.4 programs may project only these listed fields unless a later adapter
revision specifies additional fields. Optional or extension data must be modeled
through maps and accessed with Map.has_key or Map.get rather than nullable
fields.

---

### 9.4 HTTP Client

Client source is implemented.
Focused compiled-program qualification passed.
Independent source review closed the current findings.
The following contract defines its public surface.

| Operation | Result |
| --- | --- |
| `HTTP.URL.new(text: String)` | `HTTP.URL!` |
| `HTTP.Method.new(text: String)` | `HTTP.Method!` |
| `HTTP.Client.Request.new(method: HTTP.Method, url: HTTP.URL, headers: HTTP.Headers, body: Bytes)` | `HTTP.Client.Request!` |
| Bound commit of `HTTP.Client.Request` | `HTTP.Response` |

URL construction validates an absolute HTTP or HTTPS URL without DNS or network access.
It rejects credentials, fragments, whitespace, invalid hosts, and invalid ports.
It canonicalizes scheme and host case and makes the default port explicit.
Method construction validates an ASCII token and keeps its case.
Constructor errors use `HTTP.InvalidURL`, `HTTP.InvalidMethod`, or `HTTP.InvalidRequest`.

Request construction is inert.
It rejects CONNECT and headers that control authority or protocol framing.
These headers are `host`, `connection`, `upgrade`, `content-length`, `transfer-encoding`, `trailer`, `te`, and `keep-alive`.
The restriction also includes `proxy-connection`, `proxy-authorization`, and `expect`.
Every outgoing method requires explicit commit activation, including GET and HEAD.

The repeatable runtime grant is `--http-allow METHOD,ORIGIN,ADDRESS`.
It is available to `run`, `serve`, and native runtime entry points.
Each grant requires one exact case-sensitive method, one HTTP or HTTPS origin, and one numeric IP address.
The grant must contain no whitespace.
The origin must have no credentials, query, fragment, or non-root path.

Activation checks the method and canonical origin before DNS access.
It compares resolved addresses with the explicit address grants before connection.
It selects one authorized address and makes one connection attempt.
Ambient proxies cannot expand authority.
No redirect, automatic retry, tunnel, or protocol upgrade is supported.
The client requires HTTP/1.1 for every response section.

Request and response bodies each have a 1 MiB limit.
Response headers have a 64 KiB limit.
Outgoing request headers use ordinary value budgets.
A separate request-header byte limit is not specified.
At most eight informational responses can precede the final response.
Their combined header bytes have a 64 KiB limit.
The exchange has a five-second deadline and ordinary execution limits.

The bound result appears only after the complete response body and required resource release.
Valid final statuses from `200` through `599` remain response data, including error statuses and redirects.
HEAD and bodyless statuses follow their protocol body rules.
Transport and response failures produce `HTTP.ExchangeFailed`.
Host denial, cancellation, and limits keep their host diagnostic classes.

Diagnostic request snapshots keep the method, origin, root path, and header names.
They remove original path and query text, body payloads, and header value payloads.
Standalone URL diagnostic snapshots also replace the path with `/` and remove the query.
These type-specific rules do not scrub arbitrary raw program data in explicit errors or progress state.

Failure evidence keeps `stage: String`, `request_written: Bool`, and `remote_outcome: String`.
The outcome is `not_started` or `unknown`.
A transmitted request without a complete response can have an unknown remote outcome.
Recoverable errors keep this evidence in `Error.input.progress`.
Host diagnostics expose `http_progress` without header or body payloads.

### 9.5 Process Adapter

Immutable contexts, executable discovery, command construction, inspection, and bounded activation are implemented under F024.
The [F024 evidence](docs/evidence/process-context-cleanup/checkpoint.json) records interpreter, native, transport, cleanup, and stack validation results.
The [adapter design](docs/adapter-design.md#process) owns host enforcement and qualification limits.

`Process.Context` contains an environment and an absolute working directory, without execution authority.
The runner captures the initial environment and physical working directory once before program evaluation.
Repeated context observations and server callbacks use those same inputs.
Trusted embeddings and fixtures can inject initial inputs before evaluation.
The inherited `PWD` variable remains environment data. It does not select the physical working directory.

| Operation | Result and effect |
| --- | --- |
| `Process.Context.current()` | `Process.Context!`, host observation of the invocation's initial inputs. |
| `Process.Context.new(environment: Map<String, String>, directory: File.Path)` | `Process.Context!`, pure construction from explicit inputs. |
| `Process.Context.override_environment(context: Process.Context, updates: Map<String, String>)` | `Process.Context!`, pure replacement of supplied names with other names kept unchanged. |
| `Process.Context.without_environment(context: Process.Context, names: List<String>)` | `Process.Context!`, pure removal of the listed names. |
| `Process.Context.with_directory(context: Process.Context, directory: File.Path)` | `Process.Context!`, pure selection of an absolute directory. |
| `Process.Context.environment_value(context: Process.Context, name: String)` | `String!`, pure lookup with `Process.EnvironmentAbsent` for an absent name. |
| `Process.Executable.new(path: File.Path)` | `Process.Executable!`, pure construction of an absolute executable description. |
| `Process.Executable.resolve(context: Process.Context, name: String)` | `Process.Executable!`, host observation that selects an executable. |
| `Process.Command.new(context: Process.Context, executable: Process.Executable, arguments: List<String>, stdin: Bytes)` | `Process.Command!`, pure construction of an inert command. |
| `Process.Command.with_timeout(command: Process.Command, timeout_ms: Int)` | `Process.Command!`, pure selection of a positive millisecond deadline. |
| `Process.Command.with_output(command: Process.Command, mode: String)` | `Process.Command!`, pure selection of `capture` or `forward`. |

Context changes return new values and keep their inputs unchanged.
An empty environment remains empty. An empty variable value differs from an absent variable.

Executable and directory paths must be absolute and contain no NUL.
Arguments and environment values must contain no NUL.
Environment names must be nonempty and contain neither NUL nor `=`.

Invalid context inputs produce `Process.InvalidContext`. Unavailable initial inputs produce `Process.ContextUnavailable`.
Invalid executable descriptions produce `Process.InvalidExecutable`. Invalid command inputs produce `Process.InvalidCommand`.

Pure construction keeps exact lexical data without filesystem access, path resolution, or shell expansion.
Context observation and executable discovery are host observations, which pure callbacks cannot do.

Discovery uses the selected context's `PATH` for a name without `/`.
Missing `PATH` produces `Process.ExecutableAbsent`.
Empty, relative, or noncanonical search entries produce `Process.DiscoveryFailed`.
A name with `/` must be a canonical absolute path.
Discovery resolves symlinks and selects the first executable candidate before launch authorization.

An exhausted search produces `Process.ExecutableAbsent`. Other discovery failures produce `Process.DiscoveryFailed`.

Launch policy requires an exact grant for the selected resolved path and verifies its identity through launch.
An unauthorized first candidate produces `runtime.capability-denied`. The runtime does not select a later candidate.

A configured session requires these canonical inputs:

- `--process-allow SHA256,ABSOLUTE_PATH` selects each exact command path and digest.
- `--process-launcher ABSOLUTE_PATH` selects the pinned trusted helper.
- `--process-read-root ABSOLUTE_PATH` selects each child data root and allowed working directory.

Optional cleanup inputs select authority for one initial executable:

- `--process-write-root {"executable":"/absolute/tool","root":"/absolute/cache"}` selects a data-write root.
- `--process-prune-root {"executable":"/absolute/tool","root":"/absolute/prune"}` selects a namespace-removal root.
- `--process-unix-endpoint {"executable":"/absolute/tool","endpoint":"/absolute/socket"}` selects an exact Unix socket endpoint.

Without these cleanup inputs, the selected profile denies child writes and network access.
Cleanup scopes remain separate for each initial executable. Registered in-process exec chains keep that initial scope.

Both profiles deny forked and spawned descendants unless the host selects `--process-descendants`.
The [descendant profile](docs/process-descendant-ownership.md) retains the initial scope across fork, spawn, exec, and detached sessions.
It requires explicit finite host limits and a lifecycle provider that owns all supported descendants through complete cleanup.
Native Darwin activation requires admitted Endpoint Security support. Linux activation remains unavailable.
Failed admission never selects another execution profile.

Cleanup admission checks canonical roots, socket kinds, bounded directory inventories, and hardlink aliases before activation.
The [cleanup profile contract](docs/adapter-design.md#cleanup-execution-profile) defines the restrictions and qualification evidence.

These grants do not grant parent File authority.
Captured output can feed a separate parent File commit under its own grants.

Native limits are 256 arguments including `argv[0]`, 4096 environment entries, and 65536 bytes per argument or environment entry.
The command body has a 1048576-byte limit, including its length prefixes.
Paths have a 1024-byte limit. Command grants and child read roots each have a 16-entry limit.
Each initial executable has at most 16 combined mutation roots and 16 Unix endpoints.
The [native limits](docs/adapter-design.md#selected-native-admission-limits) apply separately from pure constructor validation.

The trusted launcher uses a fixed environment. Child environment values use a separate bounded command channel after confinement.
The runtime passes the context environment to the target without additional inherited entries.

The launcher normalizes specified registered ports, bootstrap authority, and task/current-thread exception slots before command admission.
This selected-slot normalization does not establish named IPC denial or arbitrary inherited endpoint removal.
The conditional work bound uses maximum host parallelism times completed lifetime under a responsive OS.
It is not a hard CPU quota. Unresolved creation or termination leaves that bound unverified.

Activation declares metadata capability `Process.run` and nominal success type `Process.Result`.
`Process.run` is not a callable builtin.
`Process.Result` has exact fields `termination: Process.Termination`, `stdout: Bytes`, `stderr: Bytes`, `output: String`, `stdout_bytes: Int`, and `stderr_bytes: Int`.
Capture retains output bytes. Forwarding returns empty byte payloads and confirmed byte counts.
Both modes retain termination and output mode.

`Process.Termination.kind` is `exited` or `signaled`.
`Process.Termination.exit_code(value) -> Int!` returns the exit code only for `exited`.
`Process.Termination.signal(value) -> Int!` returns the signal only for `signaled`.

A mismatched accessor returns `Process.TerminationKind`.
Neither type has a Lo constructor.
Nonzero exit and signal termination remain result data.
Without Process grants, ordinary execution remains available. Only attempted Process activation returns `runtime.process-unavailable`.
Configured Process policy on an unsupported backend fails session open before program evaluation.
Lo `onError` cannot handle this host diagnostic.

Command changes leave the original command unchanged.
A new command selects capture and the host's default duration.
An explicit timeout must fit a positive signed 64-bit millisecond value.
Invalid command options produce `Process.InvalidCommand`.
Construction supplies no duration or output authority.

Activation rejects a duration above the host maximum before process creation.
Forwarding requires explicit host authority and enabled Console destinations.
Forwarded bytes use Console accounting and owned sinks, including JSON event framing.

A command timeout produces recoverable `Process.Timeout` only after complete cleanup.
Cancellation, output limits, sink failure, cleanup failure, and unknown ownership remain terminal.
The [command policy](docs/process-command-policy.md) defines host limits and transport ownership.

Automatic context output contains origin and redaction status, without environment or directory payloads.
Constructor diagnostics and nested snapshots redact context, command environment, argument, and stdin payloads.
Explicit lookup and program output of a selected environment value remain available.

The inspector adds an optional `process` object to command targets and capabilities.
It contains `context`, `executable`, `arguments`, `stdin`, `timeout_ms`, and `output` input descriptions.
The context describes its `source` and `origin`, with explicit environment, directory, base, updates, or removals when present.
Origins are `inherited`, `explicit`, `derived`, or `dynamic`.
Each description uses ordinary `kind`, `type`, `node`, `span`, and `dependencies` fields, with `value` or `expression`.
It also contains `execution_profile: {required: true, status: "unavailable"}`.

Without host configuration, source inspection reports this unavailable profile status. It does not establish runtime enforcement.
Explicit executable descriptions trace the supplied `File.Path`.
Discovery descriptions keep the context, name, and dynamic dependencies.
Dynamic command descriptions retain whole-command dependencies.
Text inspection shows `execution_profile=required/unavailable` and the named inputs.
Source literals remain inspection data, while runtime snapshots omit sensitive payloads.

Native program commands configure one Process host for startup and HTTP callbacks.
The host owns native policy, the executable registry, participating File adapters, and retained shutdown.
Shutdown closes admission before it joins retained work.
Caller cancellation does not release ownership before cleanup completes.
Native Process drivers are trusted host boundaries and must enforce their selected host contract.

Generic commit execution validates the result type without a universal host qualification gate.
HTTP request handlers can commit Process commands under the same configured session. Host failures stop the server.
HTTP `onError` remains pure, so a Process commit there fails with `check.effectful-callback` before execution.
Qualification remains mandatory before standard-host native activation acceptance. Reviewed qualification probes have a separate execution gate.

---

### 9.6 Host Invocation

`Host.Invocation.current() -> Host.Invocation!` returns the immutable invocation snapshot captured before program evaluation.
The snapshot has these projections:

| Projection | Type | Meaning |
| --- | --- | --- |
| `arguments` | `List<String>` | Program arguments after the explicit CLI separator. |
| `home` | `File.Path` | Initial nonempty absolute `HOME` value. |
| `real_uid` | `Int` | Initial real UID. |
| `effective_uid` | `Int` | Initial effective UID. |
| `now_unix_ns` | `Int` | Initial wall-clock time in Unix nanoseconds. |

The operation has a host-read effect even though it returns a previously captured result.
Projection from the returned value is pure.
The value has no public constructor, equality, ordering, or checkpoint representation.
The snapshot grants no filesystem or process authority.

The compiler builds source with `lo build source.lo --output PROGRAM`.
The executable accepts `PROGRAM run [runtime options] -- [program arguments]`.
The same separator applies to `PROGRAM serve`.
The compiler rejects `run` and `serve` before source access.

The snapshot excludes runtime options, executable names, command names, and the separator.
Without the separator, `arguments` is empty.
After the separator, values that start with `-` and explicit empty arguments stay literal values.
Invalid argument encoding or argument limits produce CLI exit status 2 before evaluation.

The limits are 4096 arguments and 65536 bytes per argument, including its terminal NUL.
The full encoded argument vector and full snapshot each have a 1048576-byte limit, including their framing.
UIDs use the inclusive range `0..4294967295`.
The clock uses signed 64-bit Unix nanoseconds.
The [invocation contract](docs/file-observation-extension-design.md#argument-boundary-and-limits) defines exact framing.

The host captures arguments, `HOME`, UIDs, and the clock once.
It shares the initial result with server startup and HTTP callbacks.
It does not read another home source or recapture inputs after an environment change.
Missing or invalid home data, invalid UIDs or clock, snapshot overflow, and malformed transport produce `Host.InvocationFailed` when observed.
A captured failure does not stop a program that never invokes the operation.

Automatic output redacts home and argument values recursively, including captured removal contexts.
Explicit projections provide the selected values under ordinary output rules.
Inspection does not capture host inputs or execute observations.

`Clock.now_unix_ns() -> Int!` reads fresh wall-clock time on each call.
It returns signed 64-bit Unix nanoseconds, including negative timestamps.
It does not change the captured invocation time.
Unavailable or out-of-range clock readings produce `Clock.Failed`.
Cancellation, quota failures, and invalid trusted-provider data remain terminal.
Pure callbacks cannot call this host observation.

### 9.7 Console Output, Terminal Results, And Declared Options

`Console.Line.new(stream: String, text: String, flush: Bool) -> Console.Line!` constructs a pure inert target.
The destination must be `stdout` or `stderr`.
The UTF-8 text and one appended LF byte must fit within 1048576 bytes.
Invalid inputs produce `Console.InvalidLine` without payload text in the error input.
Automatic output and snapshots contain destination, byte count, flush selection, and redaction metadata.

A bound Console commit writes one complete record through the selected host output sink.
It returns `Console.Receipt` with `stream: String`, `bytes_written: Int`, and `flushed: Bool`.
The count includes the LF byte.
The receipt confirms a complete write and any requested flush.
Construction does not supply output authority.
Commits serialize records within the session without an external stdout/stderr merge-order guarantee.

`Console.WriteFailed` reports the destination, confirmed encoded-byte count, and `write` or `flush` stage.
It contains no output text.
This recoverable failure requires resolved output ownership.
Cancellation, invalid sink progress, quota exhaustion, and unresolved ownership remain terminal.
Confirmed earlier output remains visible after a later failure.

The CLI enables inherited stdout and stderr.
`--max-console-bytes` selects a cumulative logical-byte quota with a default of 1048576.
Zero disables this quota but keeps the per-record bound.
An admitted attempt charges its requested logical bytes before output.
Overflow and quota exhaustion produce `runtime.limit`.
Embedding hosts register cooperative output sinks explicitly.

`Program.Exit.new(code: Int, stdout: Bytes, stderr: Bytes) -> Program.Exit!` constructs pure terminal data.
Terminal values retain the supplied byte values and preserve shared identities.
The status must be from 0 through 255.
The combined payloads must fit within 1048576 bytes.
Invalid inputs produce `Program.InvalidExit` without payload bytes in the error input.
Automatic output and snapshots contain status, payload lengths, and redaction metadata.

Only the final run result selects terminal behavior.
Nested terminal values remain data, and an ordinary Int return remains an ordinary result.
Serve rejects a terminal entry type before evaluation.
The host joins Program, File, and Process cleanup before terminal output.
It verifies both destinations and reserves both payloads before either output action.
It writes stdout before stderr, with a flush for each nonempty payload.

The requested status applies only after all required output and cleanup succeed.
Execution, output, cancellation, budget, and cleanup failures override that status.
Successful application statuses 1 and 2 remain distinct from execution failure.
Pure total startup handlers return structured status and message data.
An outer flow constructs the fallible terminal result.
Embedding completion returns a status without exiting its caller's process.

`CLI.parse(arguments, flags, name, description, abbreviations) -> CLI.Options!` is a pure operation.
Its arguments have these types:

| Input | Type |
| --- | --- |
| `arguments` | `List<String>` |
| `flags` | `List<Record{name: String, aliases: List<String>, group: String, help: String}>` |
| `name`, `description` | `String` |
| `abbreviations` | `Bool` |

`CLI.Options` exposes `flags: Map<String, Bool>`, `help_requested: Bool`, and `help_text: String`.
Each canonical flag starts false and keeps declaration order.
The result retains no raw argument vector.
Invalid declarations produce `CLI.InvalidDefinition`.
Invalid arguments produce `CLI.InvalidArguments`.
Error inputs contain only the reason, index, and declared canonical candidates.

Declarations are validated before tokens are processed from left to right.
Exact spellings precede optional long-option prefix selection.
Repeated selection is idempotent, and distinct flags in one nonempty group conflict.
The reserved `-h` and `--help` options return immediately and ignore later tokens.
The parser rejects operands, bare `--`, short bundles, and assigned values.
Declaration, argument, and prefix scans charge execution steps and observe cancellation.

The [CLI contract](docs/cli-runtime-design.md) defines exact spellings, error reasons, deterministic help, and JSON console events.
JSON mode uses base64 console events on each selected destination, then the normal result envelope.
Terminal envelopes contain `exit_code` and retain `status: "ok"` for successful execution.
The [executable example](docs/examples/cli-cleanup-preview.lo) demonstrates help, argument errors, and application mode selection.

### 9.8 Program Entry And File Locks

`Program.path() -> File.Path!` observes the captured program entry path.
The native runtime captures the actual executable through operating-system identity checks.
It does not use `argv[0]` or embedded source metadata.
The path remains immutable after capture.
An embedding must inject identity explicitly or receive `Program.EntryUnavailable` when it observes the path.

`Lock.File.new(path: File.Path) -> Lock.File` constructs a pure inert target.
It grants no host authority and does not access the filesystem.
Commit requires a separate exact lock grant for an existing regular file.
`--lock-file PATH` grants that authority for a selected file.
`--lock-entry` grants that authority for the captured program entry.
Grant admission rejects symlink traversal.

Grant paths must be clean absolute paths with at most 4096 UTF-8 bytes, excluding the terminal NUL.
They have at most 256 normal components, including the basename and excluding the root.
Target path text must match an admitted grant exactly.
Entry capture can resolve an alias before identity checks and publication of the canonical path.

Commit acquires an exclusive lock without a wait and returns `Lock.Lease`.
Each acquisition uses a fresh independent open file description.
The host checks the granted identity and pathname before and after acquisition.
Contention, including repeated acquisition within one session, produces `Lock.Busy`.
Other acquisition failures produce `Lock.Failed` after successful descriptor cleanup.
Both recoverable failures contain an empty record as input.

The host admits at most 128 lock grants and 128 live lock leases per session.
Missing authority, cancellation, exceeded limits, and cleanup failures remain terminal host failures.
Lock grants do not change separately granted File or Process authority.

The session owns acquired descriptors through HTTP, Process, and File cleanup, including all retained child joins.
Ordinary value disposal cannot release a lease.
Executed children cannot inherit the acquired descriptors.
A trusted fork stub remains under retained host ownership until exec or cleanup completes.
The host checks descriptor cleanup before final output and application status selection.
A close failure prevents successful completion.

The lock applies to a file object and all its hardlinks.
It does not prevent an external pathname replacement.
A replacement object can acquire a separate lock.
Mixed interpreted/native callers contend when they select the same file object.

Both nominal values have no public fields or release operation.
Automatic output contains only redaction metadata.
Diagnostic snapshots cannot activate a lock.
The [lock contract](docs/program-lock-design.md) defines entry capture, embedding ownership, and the bounded filesystem guarantee.

## 10. Flow Definitions

A flow is a named reusable graph template.

### 10.1 Forms

```text
flow FlowName(parameter_one: TypeOne, parameter_two: TypeTwo) -> OutputType {
    statement
}
flow FlowName(parameter_one: TypeOne, parameter_two: TypeTwo) -> OutputType! {
    statement
}
flow FlowName(parameter_one: TypeOne, parameter_two: TypeTwo) -> OutputType onError ErrorHandler {
    statement
}
```

### 10.2 Flow Rules

1. A flow may appear at top level or inside another flow.
2. A flow may have zero or more parameters.
3. A flow has exactly one return statement, and that return statement must be
   the final statement in the flow body.
4. A flow body may contain bindings, nested flow definitions, commit statements, and a return statement.
5. A pure flow has no direct or indirect host observations or commit activation. Section 22 specifies the transitive rule.
6. Only pure named flows may be passed to pure data processors.
7. Adapter boundary parameters may accept effectful flows as defined by the adapter signature.
8. Lo does not support anonymous functions or lambdas in v0.4.
9. A nested flow does not implicitly capture outer values. Any required value must be passed explicitly as a parameter.
10. A plain total flow (-> T) may not use unresolved fallible expressions.
11. A fallible flow (-> T!) automatically propagates unresolved fallible expressions via error bubbling.
12. A self-handling flow (-> T onError ErrorHandler) executes like a fallible flow internally, but resolves any bubbled error through ErrorHandler before publishing its result.
13. ErrorHandler in a self-handling flow must be a pure total named flow with signature (Error) -> T.
14. A flow with commit activation must declare either -> T! or -> T onError ErrorHandler.

### 10.3 Automatic Propagation in Fallible Flows

Inside a fallible flow (-> T!) or self-handling flow (-> T onError ErrorHandler):

* if a binding expression has type U, the bound name has type U,
* if a binding expression has type U! and has no nearer flow-level handler, then on success the bound name has type U, and on failure the Error bubbles outward,
* a return expression lifts T to success when the flow returns T!,
* a return expression passes through T! unchanged when the flow returns T!.

In a self-handling flow, the nearest handler boundary is the flow signature’s onError ErrorHandler clause.

---

## 11. Match

### 11.1 Reusable Matchers

`Match.Case.new` stores one predicate and one handler as named flow references.
`Match.new` stores an ordered list of these cases and one default handler.
Both constructors are pure and total. They invoke zero predicates or handlers.

| Operation | Contract |
| --- | --- |
| `Match.Case.new(predicate: (T) -> Bool, handler: (T) -> R) -> Match.Case<T, R>` | Construct one reusable case. |
| `Match.new(cases: List<Match.Case<T, R>>, default: (T) -> R) -> Match<T, R>` | Construct an ordered matcher with a required default handler. |
| `Match.apply(request: T, matcher: Match<T, R>) -> R` | Test cases in order and invoke exactly one selected handler. |

The flow signatures in this table describe named callback parameters.
The table shows the types for pure handlers. Section 11.2 defines read-qualified types.
Each predicate must be pure and total with one parameter of type `T` and a plain `Bool` result.
Every handler, including the default, takes one parameter of type `T` and returns exactly the same result type `R`.
Handlers may read host state. Commit activation belongs in the calling flow.
`R` can be fallible. For example, fallible handlers produce `Match<T, Int!>`.
The constructors require an exact common handler result type.
An empty case list uses the input and result types of the required default handler.

```lo
flow IsPositive(value: Int) -> Bool { return Math.gt(value, 0) }
flow DescribePositive(value: Int) -> String { return String.concat("positive: ", Int.to_string(value)) }
flow DescribeOther(value: Int) -> String { return String.concat("other: ", Int.to_string(value)) }

matcher = Match.new(
    cases: List.new(Match.Case.new(IsPositive, DescribePositive)),
    default: DescribeOther
)
return 4 |> Match.apply(matcher)
```

This program returns `"positive: 4"`.
Each application passes its original request to predicates in case order.
The first predicate that returns `true` selects its handler.
Later predicates and all other handlers remain unevaluated.
If every predicate returns `false`, the default handler receives the request.
Each application performs a new selection and invokes its selected handler once.
A handler failure becomes the application's fallible result under the ordinary `T!` rules.

Matchers and cases can be passed through parameters, returned from flows, and stored in records or collections.
Named callbacks receive required context through the request value.
The compiler checks every callback body, signature, purity requirement, and reference cycle when it verifies the program.
Construction retains callback identities without invoking their bodies.
Inspection reports the possible host reads and device requirements at application.
A handler can construct a committable target, which requires an explicit later `commit`.

Automatic output identifies a case by its predicate and handler flow names.
Matcher output identifies its ordered cases and default handler name.
Diagnostic snapshots preserve these descriptions without invoking callbacks or adding host authority.

### 11.2 Host Reads

A case with a reading handler has type `Match.Case<T, R, Read>`. The compiler uses the handler's transitive effects to infer the qualifier.
A matcher has type `Match<T, R, Read>` when a case or the default may read.
Passing a matcher or case through a record, collection, or flow preserves its type and possible read effect.

A pure matcher or case value can widen to its corresponding read-qualified type with the same request and result types.
`List.new` infers the common read-qualified element type for mixed pure and reading matcher values of the same signature.
An already constructed collection keeps its exact type.
An explicitly pure matcher or case type requires pure values.

Constructing a matcher invokes neither predicates nor handlers.
Argument expressions follow ordinary call evaluation order.
Applying a read-qualified matcher contributes a read effect to the caller's transitive effect summary.
The verifier applies this rule even when the program supplies a request that would select a pure handler.
During execution, the host checks the grants for reads performed by the selected handler.

---

## 12. Error Handling

### 12.1 Expression-Level Fallibility

Expression-level fallibility is represented with T!.

### 12.2 Bubbling

If a fallible expression yields Error, then downstream dependent nodes are not evaluated. The error bubbles outward to the nearest enclosing handler boundary.

The handler boundary order is:

1. the current flow signature’s onError ErrorHandler, if present,
2. otherwise the next enclosing fallible caller flow,
3. otherwise the nearest adapter boundary with mandatory onError.

### 12.3 Self-Handling Flow Resolution

A flow declared as:

```text
flow FlowName(...) -> T onError ErrorHandler {
    ...
}
```

is internally fallible but externally total.

If an unresolved error reaches the flow boundary, control transfers to ErrorHandler(error). The handler’s total T becomes the published result of the flow.

### 12.4 Mandatory Adapter Handlers

Every adapter that invokes user flows must require a boundary onError handler.

This guarantees that uncaught bubbled errors are translated at the boundary.

### 12.5 Error Trace Enrichment

Each automatic trace frame contains the current flow name, operation name, and an input summary.
The summary keeps input field names.
Each field contains `Record{type: String}` with the value type name and no argument payload.
This rule also applies to raw header-entry lists before `HTTP.Headers.new` constructs nominal headers.

The runtime appends frames before entry into a self-handler or adapter `onError`.
The handler receives all frames accumulated before that boundary.
List callback frames identify their processor.
Their `index`, `element`, and `state` input fields use the same type-only summaries.

Explicit `Error.input` and program-authored `Error.new` content keep their ordinary data semantics and type-specific snapshot rules.
Explicit `Flow.fold` progress state also keeps its program data.
Automatic trace summaries do not remove secret text from arbitrary program-authored error data or progress state.

### 12.6 Recoverable Failure Contract

The following failures are recoverable in v0.4 and must be represented as Error
values, not hidden host exceptions:

* invalid input data accepted by a fallible constructor,
* missing data reported by a fallible lookup,
* numeric domain errors from fallible math processors,
* adapter boundary failures from fallible adapter operations,
* failed commit activation inside fallible or self-handling flows, and
* an Error returned by a fallible flow referenced by a list processor.

Inside a plain total flow, an unresolved fallible expression is a static type
error. Inside a fallible flow or self-handling flow, the same failure bubbles as
an Error according to section 10.3.

Implementations may use host exceptions internally only as an implementation
technique. Such exceptions must be caught at the implementation boundary and
translated into Error values whenever the failure is recoverable under this
specification.

---

## 13. Statements

### 13.1 Binding

```text
bound_name = expression
```

### 13.2 Flow Definition

```text
flow FlowName(target_param: ParamType) -> OutputType { ... }
```

### 13.3 Commit

```text
commit target_name
result_name = commit target_name
```

`target_name` must resolve to a previously bound nominal target.
The bound form introduces `result_name` only after activation success.
Its type is the catalog-defined success type, without `!`.
The unbound form discards the activation result.
Commit has no expression form inside arguments, pipes, or Match branches.

### 13.4 Return

```text
return return_expression
```

There is no run keyword and no export keyword in v0.4.

---

## 14. Pipe Operator

Lo uses |> as first-argument threading syntax.

### 14.1 Form

```text
left_value |> Namespace.operation(argument_two)
```

desugars to:

```text
Namespace.operation(left_value, argument_two)
```

### 14.2 Flow Form

```text
left_value |> FlowName(argument_two)
```

desugars to:

```text
FlowName(left_value, argument_two)
```

### 14.3 Fallibility-Aware Pipe

Inside fallible or self-handling flows, |> is fallibility-aware.

If the left side is fallible and the next processor or flow expects the successful type, success continues and failure bubbles automatically.

Examples:

```text
file_text = input_path
  |> File.read()
  |> String.FromBytes.new()
quotient = left
  |> Math.div(right)
```

Pipe is surface syntax only. The lowered graph remains explicit and typed.

---

## 15. Type Checking Rules

### 15.1 General Rules

* Every expression has a statically known type in v0.4.
* Every binding name must be unique within its scope.
* References must resolve to a prior binding or a named flow.
* User bindings and flow names must not shadow predeclared built-in type,
  namespace, constructor, processor, adapter, or keyword names.
* Member projection must target a type that defines the projected field.
* Processor arguments must satisfy the declared processor signature.

### 15.2 Flow-Reference Rules

* Only pure named flows may be used where a pure data processor requires a flow reference.
* Adapter boundary parameters may accept effectful flows as defined by the adapter signature.
* `HTTP.Server.new(..., handler: Name, onError: ErrorFlow) must verify:`
    * Name has signature (HTTP.Request) -> HTTP.Response or (HTTP.Request) -> HTTP.Response!
    * ErrorFlow has signature (Error) -> HTTP.Response
* Nested flows do not implicitly capture outer bindings.

### 15.3 Fallibility Rules

* A plain total flow (-> T) may not contain unresolved expressions of type U!.
* A fallible flow (-> T!) may contain unresolved expressions of type U!, which auto-propagate on failure.
* A self-handling flow (-> T onError ErrorHandler) may contain unresolved expressions of type U!, which bubble to the flow-level handler.
* A flow with commit activation must declare either -> T! or -> T onError ErrorHandler.

### 15.4 Match Rules

* `Match.Case.new` requires a pure total predicate `(T) -> Bool` and a handler `(T) -> R`.
* `Match.new` requires cases and a default handler with the same input type and exact handler result type, including fallibility.
* `Match.apply` requires a request of the matcher's input type and returns its handler result type.
* A handler may observe host state. The resulting matcher carries the `Read` qualifier.
* Every stored handler is free of commit activation, including through calls. To select an activation, return a target to the calling flow.

### 15.5 Commit Rules

* Commit accepts bound nominal File targets, `HTTP.Server`, `HTTP.Client.Request`, `Process.Command`, `Console.Line`, and `Lock.File`.
* A committed target activates exactly once per commit statement evaluation.

### 15.6 Null, Absence, and Record Rules

* The null literal has only type Null.
* Null is assignable only where the expected type is exactly Null.
* No type in v0.4 is implicitly nullable.
* v0.4 has no optional record fields.
* A Record{ ... } value must contain exactly the declared fields when checked
  against an exact record type.
* Missing map data is represented by Map.get returning Error, not by returning
  null.
* A future revision may add first-class optional data, such as Option<T> or
  broader union types, but v0.4 does not include those features.

---

## 16. Operational Semantics for HTTP

### 16.1 Startup

1. Evaluate top-level bindings.
2. Construct the server with HTTP.Server.new(...).
3. Activate the server with commit target_server.

### 16.2 Request Lifecycle

1. The HTTP adapter parses incoming wire bytes into an HTTP.Request value.
2. If request parsing or request-level boundary handling fails before the handler is entered, the adapter invokes its mandatory onError flow.
3. The configured handler flow is invoked with the request.
4. Pure graph nodes are evaluated.
5. Unresolved fallible expressions bubble outward.
6. If an uncaught error reaches the adapter boundary, the adapter invokes its mandatory onError flow.
7. If the selected path explicitly evaluates to effects and commits them, they execute in source order.
8. The final HTTP.Response is serialized and sent.

---

## 17. Surface Grammar

This grammar is normative for v0.4. It is written in EBNF-style notation.
Semantic rules in sections 10, 12, and 15 may reject programs that are
syntactically valid.

Reserved lower-case keywords are:

* flow
* return
* commit
* onError
* true
* false
* null

Built-in type, namespace, constructor, processor, and adapter names are
predeclared. User bindings and flow names must not shadow predeclared names.

```ebnf
Program                  = Separator*, TopLevelBody?, Separator* ;
TopLevelBody             = TopLevelStatement, (Separator+, TopLevelStatement)* ;
TopLevelStatement        = BindingStatement | FlowDefinition | CommitStatement | ReturnStatement ;
BindingStatement         = Identifier, "=", Expression ;
CommitStatement          = [ Identifier, "=" ], "commit", Identifier ;
ReturnStatement          = "return", Expression ;
FlowDefinition           = "flow", Identifier, "(", ParameterList?, ")", "->", FlowReturnSignature, Block ;
FlowReturnSignature      = TypeExpression | NonFallibleTypeExpression, "onError", Identifier ;
ParameterList            = Parameter, (",", Parameter)*, ","? ;
Parameter                = Identifier, ":", TypeExpression ;

Block                    = "{", Separator*, FlowBody, Separator*, "}" ;
FlowBody                 = ReturnStatement | FlowPrefixStatements, Separator+, ReturnStatement ;
FlowPrefixStatements     = FlowPrefixStatement, (Separator+, FlowPrefixStatement)* ;
FlowPrefixStatement      = BindingStatement | FlowDefinition | CommitStatement ;

Expression               = PipeExpression ;
PipeExpression           = PrimaryExpression, ("|>", PipeTarget)* ;
PipeTarget               = QualifiedName, "(", ArgumentList?, ")" ;

PrimaryExpression        = CallExpression | ProjectionExpression | ReferenceExpression | LiteralExpression | ParenthesizedExpression ;
CallExpression           = QualifiedName, "(", ArgumentList?, ")" ;
ProjectionExpression     = Identifier, ".", MemberLabel, (".", MemberLabel)* ;
ReferenceExpression      = Identifier ;
ParenthesizedExpression  = "(", Expression, ")" ;

ArgumentList             = Argument, (",", Argument)*, ","? ;
Argument                 = NamedArgument | Expression ;
NamedArgument            = MemberLabel, ":", Expression ;

LiteralExpression        = StringLiteral | IntegerLiteral | FloatLiteral | BooleanLiteral | NullLiteral ;
BooleanLiteral           = "true" | "false" ;
NullLiteral              = "null" ;

TypeExpression           = NonFallibleTypeExpression, "!"? ;
NonFallibleTypeExpression = BaseTypeExpression | GenericTypeExpression | RecordTypeExpression ;
BaseTypeExpression       = QualifiedName ;
GenericTypeExpression    = QualifiedName, "<", TypeList, ">" ;
TypeList                 = TypeExpression, (",", TypeExpression)*, ","? ;
RecordTypeExpression     = "Record", "{", FieldTypeList?, "}" ;
FieldTypeList            = FieldType, (",", FieldType)*, ","? ;
FieldType                = MemberLabel, ":", TypeExpression ;

QualifiedName            = Identifier, (".", MemberLabel)* ;
MemberLabel              = Identifier | "flow" | "return" | "commit" | "onError" | "true" | "false" | "null" ;
Separator                = Newline | ";" ;
```

Disambiguation rules:

A binding with `commit` after `=` is a bound commit statement.
It is not an expression binding.

1. Pipe expressions are left associative and have lower precedence than calls,
   projections, references, literals, and parenthesized expressions.
2. An identifier chain followed immediately by "(" is parsed as CallExpression.
3. An identifier chain containing "." and not followed by "(" is parsed as
   ProjectionExpression.
4. A single identifier not followed by "(" or "." is parsed as
   ReferenceExpression.
5. In an argument list, parse `MemberLabel ":" Expression` as `NamedArgument`.
   Parse all other arguments as positional expressions.
6. A self-handling flow return signature uses NonFallibleTypeExpression on the
   left side of onError. A fallible self-handling return such as T! onError H is
   invalid in v0.4.

### 17.1 Lexical Rules

Source files contain UTF-8 text without a byte order mark.
Identifiers use ASCII letters, ASCII digits, and underscores.
The first character must be a letter or underscore.
The single underscore is reserved.
Keywords cannot serve as identifiers.

Names are case-sensitive.
Keywords can serve as member labels, as specified in section 22.1.

Spaces and horizontal tabs separate tokens.
A newline is LF or CRLF.
A lone carriage return is invalid.
The sequence `//` starts a comment outside a string literal.
A comment ends before the next newline or at the end of the file.
Block comments are not part of the grammar.

Strings use double quotes.
A string contains Unicode scalar values and the escape sequences listed below.
Raw control characters are invalid inside a string.
A string cannot contain a raw newline.

| Escape | Value |
| --- | --- |
| `\"` | Double quote |
| `\\` | Backslash |
| `\n` | Line feed |
| `\r` | Carriage return |
| `\t` | Horizontal tab |
| `\b` | Backspace |
| `\f` | Form feed |
| `\uXXXX` | One Unicode scalar specified by four hexadecimal digits |
| `\UXXXXXXXX` | One Unicode scalar specified by eight hexadecimal digits |

An escape must identify a Unicode scalar.
Surrogate code points and values above `U+10FFFF` are invalid.
No other escape sequence is valid.

Integer literals use decimal digits with an optional leading minus sign.
Zero is `0` or `-0`.
Other integer literals start with a nonzero digit after the optional sign.

A float literal adds a decimal fraction, an exponent, or both to this integer form.
A decimal point must have digits on each side.
An exponent starts with `e` or `E`, followed by an optional sign and at least one digit.
Numeric separators and nondecimal numeric literals are invalid.
The lexer retains the exact numeric text.

Newlines inside argument lists, parameter lists, type argument lists, record types, and parenthesized expressions are whitespace.
Outside these constructs, newlines separate statements.
A newline directly before or after `|>` continues the same expression.
Blank lines and comments can occur in such a continuation.
A semicolon always separates statements and cannot continue an expression.
Whitespace can occur between the components of a qualified name and before its call parenthesis.

---

## 18. Built-in Operation Index

### 18.1 Constructors

* `Scalar.new`
* `String.new`
* `Bytes.new`
* `Int.new`
* `Float.new`
* `Bool.new`
* `List.new`
* `Map.new`
* `Record.new`
* `Range.new`
* `Match.Case.new`
* `Match.new`
* `Error.new`
* `File.Path.new`
* `String.FromBytes.new`
* `HTTP.Server.new`
* `HTTP.Headers.new`
* `HTTP.Headers.values`
* `HTTP.URL.new`
* `HTTP.Method.new`
* `HTTP.Client.Request.new`
* `Process.Context.new`
* `Process.Executable.new`
* `Process.Command.new`
* `HTTP.Response.new`
* `HTTP.Response.Text.new`
* `HTTP.Response.Bytes.new`
* `String.FromScalars.new`
* `Device.new`
* `Tensor.new`
* `Parameters.new`
* `Gradients.new`
* `Optimizer.SGD.Config.new`
* `Optimizer.AdamW.Config.new`
* `Optimizer.SGD.State.new`
* `Optimizer.AdamW.State.new`

### 18.2 Pure Processors

Purity excludes host observations and commit activation, including transitive calls.
A pure operation can still be fallible.
The numeric and training operations in section 24 are also pure.
Device access has a separate resource summary.

| Operation family | Signatures and rules |
| --- | --- |
| Float arithmetic and conversions | [24.1](#241-binary64-arithmetic) |
| Tensor metadata, transfers, and observation | [24.2](#242-tensor-values-and-shape-boundaries) |
| Tensor arithmetic and layout | [24.3](#243-tensor-operation-set) |
| `Autodiff.grad` | [24.5](#245-reverse-mode-autodiff-and-backpropagation) |
| Parameters, gradients, and `Autodiff.stop` | [24.6](#246-parameters-and-gradient-lifecycle) |
| SGD and AdamW transitions | [24.7](#247-sgd-and-adamw) |
| Checkpoints and training-state transfers | [24.9](#249-model-checkpoints-and-training-state-transfers) |
| Text, bytes, collection boundaries, lexical paths, globs, and command display | [8.10](#810-pure-value-boundaries) |

* `Process.Context.override_environment`
* `Process.Context.without_environment`
* `Process.Context.with_directory`
* `Process.Context.environment_value`
* `Process.Termination.exit_code`
* `Process.Termination.signal`
* `File.Path.eq`
* `Scalar.eq`
* `String.concat`
* `String.upper`
* `String.lower`
* `String.length`
* `String.eq`
* `Int.to_string`
* `Range.contains`
* `Range.is_empty`
* `Match.apply`
* `Math.add`
* `Math.sub`
* `Math.mul`
* `Math.div`
* `Math.mod`
* `Math.lt`
* `Math.lte`
* `Math.gt`
* `Math.gte`
* `Math.eq`
* `Math.sum`
* `Math.product`
* `Math.min`
* `Math.max`
* `Map.has_key`
* `Map.get`
* `Record.merge`
* `List.map`
* `List.filter`
* `List.fold`
* `List.flat_map`
* `List.length`
* `List.unfold`

### 18.3 Fallible Constructors and Processors

Section 24 defines numeric, tensor, autodiff, gradient, optimizer, and device failures.
Section 9.1 defines File observations, removal constructors, and their failure kinds.
Section 8.8 defines callback failure propagation for `Flow.fold`.
Sections 9.2 and 9.4 define HTTP constructor failure kinds.
Section 9.5 defines context observation, discovery, Process construction, termination accessors, activation errors, and host unavailability.

Section 9.6 defines the invocation snapshot and `Host.InvocationFailed`.
Section 9.7 defines Console construction and activation, terminal construction, and declared option parsing failures.
Section 9.8 defines entry observation and exclusive lock failures.

The following operations are fallible. Each listed failure is recoverable and
must produce an Error with at least the listed kind string. Implementations may
include additional fields in Error.input when useful.

* `String.FromBytes.new(bytes: Bytes) -> String!`
  * Failure: bytes are not valid UTF-8.
  * Required Error.kind: String.new("UTF8.InvalidBytes")
* `Math.div(left_value, right_value) -> Int!`
  * Failure: right_value is zero.
  * Required Error.kind: String.new("Math.DivideByZero")
* `Math.mod(left_value, right_value) -> Int!`
  * Failure: right_value is zero.
  * Required Error.kind: String.new("Math.ModuloByZero")
* `Math.min(number_list) -> Int!`
  * Failure: number_list is empty.
  * Required Error.kind: String.new("Math.EmptyList")
* `Math.max(number_list) -> Int!`
  * Failure: number_list is empty.
  * Required Error.kind: String.new("Math.EmptyList")
* `Map.get(target_map, target_key) -> ValueType!`
  * Failure: target_key is not present in target_map.
  * Required Error.kind: String.new("Map.MissingKey")
* `File.read(file_path) -> Bytes!`
  * Failure: the host cannot read the path as bytes, including not-found,
    permission-denied, and non-file cases.
  * Required Error.kind: String.new("File.ReadFailed")
* `Process.Executable.new(path) -> Process.Executable!`
  * Failure: the path is relative or contains NUL.
  * Required Error.kind: String.new("Process.InvalidExecutable")
* `Process.Context.current() -> Process.Context!`
  * Failure: the invocation's initial inputs are unavailable.
  * Required Error.kind: String.new("Process.ContextUnavailable")
* `Process.Context.new(environment, directory) -> Process.Context!`
  * Failure: the environment or directory violates section 9.5.
  * Required Error.kind: String.new("Process.InvalidContext")
* `Process.Context.override_environment(context, updates) -> Process.Context!`
  * Failure: an environment update violates section 9.5.
  * Required Error.kind: String.new("Process.InvalidContext")
* `Process.Context.without_environment(context, names) -> Process.Context!`
  * Failure: an environment name violates section 9.5.
  * Required Error.kind: String.new("Process.InvalidContext")
* `Process.Context.with_directory(context, directory) -> Process.Context!`
  * Failure: the directory violates section 9.5.
  * Required Error.kind: String.new("Process.InvalidContext")
* `Process.Context.environment_value(context, name) -> String!`
  * Failure: the environment variable is absent.
  * Required Error.kind: String.new("Process.EnvironmentAbsent")
* `Process.Executable.resolve(context, name) -> Process.Executable!`
  * Failure: discovery finds no executable, or a discovery operation fails.
  * Required Error.kind: String.new("Process.ExecutableAbsent") or String.new("Process.DiscoveryFailed"), respectively.
* `Process.Command.new(context, executable, arguments, stdin) -> Process.Command!`
  * Failure: the command inputs violate section 9.5.
  * Required Error.kind: String.new("Process.InvalidCommand")
* `Process.Command.with_timeout(command, timeout_ms) -> Process.Command!`
  * Failure: the timeout is not a positive signed 64-bit millisecond value.
  * Required Error.kind: String.new("Process.InvalidCommand")
* `Process.Command.with_output(command, mode) -> Process.Command!`
  * Failure: the output mode is not `capture` or `forward`.
  * Required Error.kind: String.new("Process.InvalidCommand")
* Any list processor invocation whose referenced pure flow is fallible.
  * Failure: the referenced flow returns Error for an element.
  * Required Error.kind: the original Error.kind returned by the referenced
    flow. The Error trace must add list processor context as described in
    section 12.5.

Ordinary adapter activation errors are recoverable inside fallible and self-handling flows.
A failed `File.Append` commit produces `File.AppendFailed`.
A failed `File.Write` commit produces `File.WriteFailed`.
A failed `HTTP.Server` startup produces `HTTP.ServerStartFailed`.
At top level, these errors abort activation and produce an Error diagnostic.
`Process.ExecutionFailed` is an ordinary activation error from the trusted injected lifecycle.
Host cancellation, timeout, output limits, and cleanup failures remain outside Lo fallibility and handlers.
Lo errors and automatic diagnostics keep Process counts and status without raw partial stdout or stderr.
Trusted Go `ProcessFailure` retains bounded partial bytes.
Failure progress includes `start_confirmed`, which records known primary creation through the trusted lifecycle.
It does not show target execution.
An owned pending launch can have unknown creation status.
Cancellation before creation has complete cleanup only when release guarantees no future child or owned resource.
Unresolved ownership causes a host cleanup failure.
Progress records stay immutable after return.
Host diagnostics remain outside Lo fallibility and handlers.
Unsupported or unconfigured Process activation returns `runtime.process-unavailable` and cannot be recovered by Lo code.

### 18.4 Committable Targets

* `File.Remove.new`
* `File.Remove.checked`
* `File.Tree.Remove.checked`
* `File.Append.new`
* `File.Write.new`
* `HTTP.Server.new`
* `HTTP.Client.Request.new`
* `Process.Command.new`

---

## 19. Examples

### 19.1 Dynamic Filtering with Context

```lo
flow IsAboveThreshold(context_data: Record{ limit: Int }, target_value: Int) -> Bool {
    return Math.gt(target_value, context_data.limit)
}
raw_numbers = List.new(Int.new(4), Int.new(12), Int.new(20))
threshold_config = Record.new(limit: Int.new(10))
filtered_numbers = raw_numbers |> List.filter(threshold_config, IsAboveThreshold)
return filtered_numbers
```

### 19.2 Round-trip String Processing

```lo
flow IsVowel(target_scalar: Scalar) -> Bool {
    vowels = Map.new(
        Record.new(key: Scalar.new("a"), value: true),
        Record.new(key: Scalar.new("e"), value: true),
        Record.new(key: Scalar.new("i"), value: true),
        Record.new(key: Scalar.new("o"), value: true),
        Record.new(key: Scalar.new("u"), value: true)
    )
    return Map.has_key(vowels, target_scalar)
}

flow ExtractVowels(input_text: String) -> String {
    vowel_scalars = input_text |> List.filter(IsVowel)
    return vowel_scalars |> String.FromScalars.new()
}
```

### 19.3 Evaluating Branches to Committable Effects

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

### 19.4 Count a Letter in a File with Self-Handling Flow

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

### 19.5 HTTP Division with Bubbled Error Handling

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

### 19.6 Pragmatic List Sum

```lo
numbers = List.new(Int.new(1), Int.new(2), Int.new(3), Int.new(4))
total = numbers |> Math.sum()
return total
```

---

## 20. Conformance Matrix

An implementation should maintain a conformance suite with at least the cases
below. "Reject" means parser rejection for syntax-only failures and type-checker
rejection for syntactically valid programs that violate semantic rules.

| Area | Positive case | Negative case |
| --- | --- | --- |
| Program and separators | A file with bindings, flows, commits, and a final top-level return separated by newlines or semicolons. | A top-level return followed by another top-level statement. |
| FlowDefinition and Block | `flow AddOne(value: Int) -> Int { return Math.add(value, Int.new(1)) }` | A flow body with no return statement or a return statement before a later binding. |
| FlowReturnSignature | `flow Read(path: File.Path) -> Bytes! { return File.read(path) }` | `flow Bad(path: File.Path) -> Bytes! onError Handle { return File.read(path) }` |
| ParameterList | `flow Pair(left: Int, right: Int,) -> Int { return Math.add(left, right) }` | Duplicate parameter names in one flow definition. |
| TypeExpression | `Map<String, List<Int!>>` and `Record{ limit: Int }` in parameter or field positions. | `Int!!`, a record field without `:`, or a generic type with an empty type list. |
| LiteralExpression | String, integer, float, boolean, and null literals produce their declared literal types. | A malformed string literal or using `Null` as a null literal. |
| QualifiedName and CallExpression | `HTTP.Response.Text.new(status: Int.new(200), body: String.new("ok"))` | `Unknown.Namespace.call()` when Unknown.Namespace is not predeclared or bound. |
| ProjectionExpression | `request.body` where request has type HTTP.Request. | `value.missing` where value's type has no field missing. |
| PipeExpression | `Int.new(10) |> Math.div(Int.new(2))` | `Int.new(10) |> Math.div` without a call argument list. |
| Reusable matcher | `Match.new(List.new(Match.Case.new(IsPositive, Describe)), Other)` with pure named callbacks of the required signatures. | A predicate that reads or is fallible, a committing handler, or different handler result types. |
| Matcher application | `value |> Match.apply(matcher)` where matcher has type `Match<T, R>` and value has type `T`. | A request whose type differs from the matcher's input type. |
| NamedArgument | `HTTP.Response.Text.new(status: Int.new(200), body: String.new("ok"))` | Duplicate named arguments for the same parameter. |
| Fallible binding in total flow | A total flow that only uses total expressions. | `flow Bad(path: File.Path) -> Bytes { return File.read(path) }` |
| Fallible propagation | `flow Read(path: File.Path) -> Bytes! { bytes = File.read(path); return bytes }` | Treating a `T!` expression as `T` outside a fallible or self-handling boundary. |
| Self-handling flow | `flow SafeRead(path: File.Path) -> Bytes onError EmptyBytes { return File.read(path) }` | A self-handling flow whose handler is effectful or has the wrong output type. |
| Adapter onError | `HTTP.Server.new(port: Int.new(8080), handler: Handle, onError: HttpError)` | `HTTP.Server.new(port: Int.new(8080), handler: Handle)` |
| Recoverable standard failures | `Math.div(Int.new(1), Int.new(0))` produces Error.kind `Math.DivideByZero` inside a fallible boundary. | A recoverable divide-by-zero escaping as a host exception visible to Lo code. |
| Null rejection | `nothing = null` binds a value whose type is Null. | Passing `null` or `Null` to `String.concat`, `Math.add`, `File.Path.new`, or `HTTP.Response.Text.new` where another type is required. |
| Record exactness | `Record.new(limit: Int.new(10))` satisfies `Record{ limit: Int }`. | A value checked against `Record{ limit: Int }` that omits limit, adds another field, or sets `limit: null`. |
| Map construction | `Map.new(Record.new(key: String.new("a"), value: Int.new(1)))` satisfies `Map<String, Int>`. | `Map.new(Record.new(name: String.new("a"), value: Int.new(1)))` because the entry field must be named key. |
| Comparable domains | `Range.new(start: Int.new(1), end: Int.new(3), include_start: true, include_end: true)` and `Map<String, Int>`. | `Range<Bytes>` or `Map<List<Int>, String>` because those key/endpoint types are not comparable in v0.4. |
| Map absence | `Map.has_key(values, key)` is total and `Map.get(values, key)` is fallible. | Treating a missing map value as a nullable successful value. |
| List flow references | `List.filter(numbers, IsPositive)` where IsPositive is pure and `(Int) -> Bool`. | Passing an anonymous function, an effectful flow, or a flow with the wrong parameter order to a list processor. |
| Commit activation | `action = File.Append.new(path, Bytes.new(text))` followed by `receipt = commit action` in a fallible or self-handling flow. | `commit text` where text has type String, or any commit inside a plain total flow. |
| Predeclared name shadowing | `flow UserHandler(request: HTTP.Request) -> HTTP.Response { return HTTP.Response.Text.new(status: Int.new(200), body: String.new("ok")) }` | `flow String(value: Int) -> Int { return value }` or `HTTP = String.new("x")`. |
| Grammar examples | Every example in section 19 parses under section 17 and type-checks under section 15. | Any section 19 example relying on an undeclared non-standard processor or undocumented precedence rule. |

## 21. Summary

Lo v0.4 is a typed declarative dataflow language with:

1. explicit .new(...) construction,
2. pure processors,
3. named flows only,
4. typed File, HTTP, and Process adapters,
5. reusable matcher construction and application,
6. a first-argument threading operator |>,
7. a pragmatic Math namespace,
8. general-purpose `List<T>` sequences and dense `Tensor<FP32>` arrays,
9. explicit activation through commit for side effects and activatable adapters,
10. atomic Null and built-in nominal composite Error,
11. built-in fallible types via T!,
12. error bubbling by default,
13. self-handling flows through signature-level onError, and
14. mandatory adapter-level onError flows to guarantee a boundary catch.

The implementation includes the lexer, parser, type checker, checked graph, native compiler, and Rust runtime.
File, HTTP, and Process adapters use explicit host grants.
Tensor training includes reverse-mode autodiff, gradient operations, SGD, and AdamW.
Sections 24.1 through 24.9 define numeric, device, and checkpoint contracts.

## 22. Verifier Contract Details

### 22.1 Names and Flow References

Each block declares all its flow names before verification of its statements.
A flow name is visible in its declaration block and nested blocks.
A nested flow name is not visible outside its declaration block.
Parameters and local bindings share the namespace of their flow body.
Local bindings can reference only earlier value bindings in the same invocation.
Flow bodies cannot capture values from another invocation or from top-level bindings.

Flow references are valid only in declared callback and handler positions.
They are not ordinary values and cannot form aliases through bindings.
The verifier rejects cycles through calls, callbacks, and handler references.
This rule includes references stored in adapters, matchers, and matcher cases.
Their construction stores callback references for the declared invocation phase.

Record field names and member names can use reserved keywords.
Named argument labels can also use reserved keywords.
These labels do not declare variables.

### 22.2 Transitive Effects

A pure flow has no host observations or commit activation, directly or through invoked flows.
The summaries keep `reads`, `commits`, and `devices` separate.
Device requirements alone do not make a callback impure.

List callbacks, Flow processor callbacks, and stored matcher callbacks participate in the same transitive analysis.
An unused nested definition does not change the enclosing flow summary.
Adapter construction keeps handler requirements without executing the handlers.
The verifier checks all flow bodies, including unused flows.

| Position | Rule |
| --- | --- |
| List callback | Pure named flow. |
| Matcher case predicate | Pure total named flow with one request parameter. |
| Matcher case or default handler | Named flow with one request parameter and the matcher's exact result type. Host observations are permitted and tracked at application. Commit activation is disallowed. |
| Flow self-handler or adapter `onError` | Pure total named flow. |
| `Flow.fold` or `Flow.worklist` callback | Host observations and commits permitted under ordinary fallibility rules. |
| HTTP request handler | Host observations and commits permitted under its declared signature. |

A flow with commit activation must have a fallible output or a self-handler.
An observation alone does not require that declaration.
A branch can construct a target for a later commit.
The runtime must keep observation order, invocation count, failure order, and selected branches.
It must not repeat, cache, or speculate host observations as pure calculations.

### 22.3 Fallible Values

A fallible value has a success tag or a failure tag.
The failure payload is an `Error` value.
`Error` by itself is ordinary nominal data.
In a context that expects `T!`, a value of type `T` becomes a tagged success.
In that context, an `Error` becomes a tagged failure when `T` is not `Error`.
An `Error` supplied where `Error!` is expected becomes a tagged success.

Explicit expected types can retain tagged values in parameters, record fields, and collection elements.
Thus, `List<Int!>` contains tagged elements, while `List<Int>!` has one tag for the complete list.
An expected fallible type retains the tag instead of automatic propagation.
Other consumers of `T!` can obtain `T` only inside a fallible or self-handling flow.
The graph contains an explicit propagation operation for such a consumer.

For `Map<K, T!>`, `Map.get` returns `T!` with one failure tag.
A present key returns its stored fallible value.
A missing key returns `Map.MissingKey` as a failure of the same type.
Conversion from an exact record to bare `Record` preserves an enclosing failure tag.

A fallible or self-handling flow propagates fallible binding results before it publishes the binding.
A plain total flow rejects a fallible binding result.
At top level, a binding retains its fallible type.
Top-level composition cannot implicitly remove that type modifier.
A final top-level return can publish a fallible result.

Branches with types `T` and `T!` unify to `T!`.
Other branch types must be equal after contextual construction.
The verifier does not add optional fields or widen exact record shapes.
A return from a fallible flow uses its declared output as the expected type.
A return from a self-handling flow permits propagation to its declared handler.

### 22.4 Constructor and Argument Contracts

`Int.new`, `String.new`, `Float.new`, and `Bool.new` accept one value of their output type.
`Bytes.new(value: String)` encodes its input as UTF-8 bytes.
`String.FromBytes.new(bytes: Bytes)` validates the complete UTF-8 sequence before it returns a String.
`Scalar.new` accepts a Scalar or a statically known String with exactly one Unicode scalar.
The verifier rejects a String input whose length it cannot establish.
`Float` uses finite IEEE 754 binary64 values in the reference implementation.
The verifier rejects float literals outside that finite representation.
`Float.new` preserves its Float input without implicit integer conversion.
`Tensor.new` converts each Float input to FP32 explicitly.
Section 24.2 defines its shape and element-count boundaries.
Sections 24.6 and 24.7 define Parameter schemas, gradient boundaries, and validated optimizer configs.

Fixed signatures accept positional arguments, named arguments, or a positional prefix followed by named arguments.
A positional argument cannot follow a named argument.
Each parameter receives exactly one argument.
Arguments evaluate in source order, including arguments supplied by a pipe.
The pipe supplies the first positional argument.

`List.new`, `Map.new`, and `String.concat` accept positional arguments only.
`Record.new` accepts named fields only.
Record fields must be unique.
`List.new()` and `Map.new()` need an expected collection type.
List callbacks use positional arguments with the flow reference last.

`Record.merge` accepts two exact records.
Its result keeps the right field when a field occurs in each input.
The output field types come from these selected fields.
Bare `Record` accepts an exact record of any shape, but does not expose unknown fields for projection.

### 22.5 Match Contracts

A reusable matcher stores its ordered cases and one default handler as immutable data.
Constructor argument expressions follow ordinary call evaluation order.
The constructors invoke zero predicates and handlers.
`Match.apply` receives a request and a matcher, tests predicates in case order, and invokes the first matching handler.
It invokes the default handler when every predicate returns `false`.
Later predicates and all unselected handlers remain unevaluated.
Repeated applications perform fresh selection for their supplied requests.
The verifier validates all stored callback signatures, bodies, effects, and reference cycles, including unused callbacks.
Case and default handlers have one exact common result type, including fallibility.
Stored callback references are preserved when a matcher passes through a flow, record, or collection.

A read-qualified matcher contributes the static read effect at `Match.apply`.
Reads inside a selected handler occur in that handler's evaluation order.

---

## 23. Runtime Contracts

The native runtime implements evaluation order, errors, authorization rules, and logical execution limits.

### 23.1 Numeric and Collection Results

Integer operations use exact mathematical integers within the host execution budget.
Division removes the fractional part toward zero.
The following relation defines the remainder for a nonzero divisor:

```text
left = Math.div(left, right) * right + Math.mod(left, right)
```

A nonzero remainder has the sign of the left operand.
Division by zero produces `Math.DivideByZero`.
Remainder calculation with a zero divisor produces `Math.ModuloByZero`.

The sum of an empty integer list is zero.
The product of an empty integer list is one.
The minimum and maximum of an empty integer list produce `Math.EmptyList`.

Map construction evaluates all entries in source order.
For a repeated key, the last entry supplies the value.
The key retains its first position in serialized map output.
A lookup returns the stored fallible tag when the map value type is fallible.
It does not add another fallible tag.

List processors invoke callbacks in element order.
A failed callback stops the processor before its next invocation.
An empty fold returns its initial state.
Unfold uses the previous callback result as its next state.
A zero or negative unfold count produces an empty list without callback invocation.
A count above the host limit produces a host failure before callback invocation.

### 23.2 Comparison and Ranges

Integer comparison uses mathematical order.
Scalar comparison uses Unicode scalar order.
String comparison uses scalar order at the first unequal position.
A string precedes a longer string that has the complete shorter string as its prefix.

A range contains values between its endpoints under their type's order.
Each endpoint participates only when its corresponding inclusion flag is true.
A start after the end produces an empty range.
Equal endpoints produce an empty range unless both inclusion flags are true.
An open range between consecutive values is also empty.

Consecutive integers differ by one.
Consecutive scalars exclude the Unicode surrogate interval.
The immediate successor of a string is that string with one final U+0000 scalar.
String case conversion uses the Unicode tables of the pinned Go toolchain.
It applies the simple upper or lower mapping to each scalar.

### 23.3 Evaluation Order

The runtime evaluates statements in source order.
It evaluates every binding in an entered body, including bindings without later references.
A binding reference uses the stored value without another evaluation of its initializer.
Each flow invocation has its own parameter and binding values.

Call arguments evaluate in source order, independent of their named parameter positions.
A pipe evaluates its left expression before its explicit arguments.
Match evaluation follows section 22.5.
Constructing matcher values invokes zero callbacks. Applying a matcher invokes only the reached predicates and selected handler.

Every evaluated `File.read` performs a new boundary read.
Separate reads of one path can return different contents.
The runtime does not combine reads or move them across branch, invocation, or handler boundaries.

An unresolved failure stops the current evaluation at its propagation operation.
Later arguments and statements in that evaluation do not execute.
The first failure reached in evaluation order takes precedence.
A handler begins only after propagation reaches its boundary.

Section 22.3 controls stored fallible values.
A top-level binding can retain a failure as data while later statements execute.
A fallible or self-handling flow propagates an unresolved binding failure even when later statements do not reference that binding.
A top-level return with an outer failure tag produces an unhandled Lo error.
Failure tags inside returned containers remain data.

### 23.4 Runtime Error Context

An operation error retains its required kind and immediate input record.
Fixed operation inputs use the canonical parameter names from the built-in catalog.
An explicit `Error.new` keeps its supplied input record and starts with empty trace and fold progress metadata.
Stored errors retain their trace until propagation adds a frame.

A flow boundary adds one frame before invocation of its self-handler.
A fallible flow also adds one frame before publication of a failed result.
The frame contains the flow name, failure operation, and named input type summaries.
Each automatic input field contains only `Record{type: String}`.
A caller records the failed callee as its operation.
The input record can be empty for a flow without parameters.

A failed list callback adds its flow frame before the list processor frame.
The processor frame contains the enclosing flow name and processor name.
Its input contains an `index` type summary.
It also contains an `element` type summary when the processor has an input list.
A fold or unfold frame also contains a `state` type summary.

The processor frame precedes the enclosing flow boundary frame.
At top level, the processor frame uses an empty flow name.

An unavailable operation name uses an empty string.
Unavailable input context uses an empty record.
Trace updates construct a new error value and do not change stored errors.
Authorization denial, cancellation, and execution limits are host failures.
Lo handlers cannot catch these host failures.

### 23.5 Host Execution Contract

The host supplies adapter authorization and execution limits.
A successful check or inspection does not grant authorization.
Each boundary operation uses its actual runtime target for authorization.
A calculated path receives no authorization from its source expression alone.

The reference CLI denies file reads unless a supplied directory root contains the resolved path.
Relative program paths resolve from the invocation directory.
Path normalization removes `.` and resolves `..` before root selection.
The most specific matching root supplies the file operation.
Root access rejects symlinks that escape that root.
It also rejects absolute symlinks.
An authorized path that cannot supply bytes produces `File.ReadFailed`.
UTF-8 decoding rejects invalid bytes with `UTF8.InvalidBytes`.

The compiler design specifies CLI authorization inputs, resource limits, and result serialization.
Host limits do not change the declared fallibility of Lo operations.
An exceeded limit aborts execution with a host diagnostic.

### 23.6 File and Server Activation

File target construction does not access a file.
An evaluated commit activates its target once.
Two evaluated commits of the same target cause two activations.
Commits execute in source order within their invocation.
A failed commit stops the current body before later statements execute.
An applicable self-handler can return a result to the caller, as specified in section 23.4.

`File.Append.new` constructs an append target from Bytes.
`Bytes.new(text)` explicitly encodes text as UTF-8.
`File.Write.new` constructs a replacement target from Bytes.
Activation writes the supplied bytes.
Both operations create the target file if it does not exist.
They do not create missing parent directories.
A failed activation uses the error kind specified in section 18.3.
Its input record contains `file_path` and `file_content`.

Both File removal constructors follow the batch contract in section 9.1.
Removal diagnostics retain ordered entry snapshots and a progress record with counts, observed bytes, failed index, and stage.
The host fields are `removal_entries` and `removal_progress`.

Write and append host failures expose `write_progress` with `bytes_written: Int` and `stage: String`.
A host failure can expose `last_completed_activation` with `operation`, `span`, and `receipt`.
This record identifies the latest completed activation in the invocation.
It does not describe the current partial operation.
The invocation keeps only its latest completed activation record.
Diagnostic evidence does not create a result binding.

Cleanup cancellation must keep the original operation failure class.
Recoverable write errors keep `cleanup_errors: List<String>` in `Error.input`.
Host diagnostics expose `cleanup_errors` as a JSON array.

`Flow.fold` adds cumulative state as specified in section 8.8.
CLI runs preserve this state through session and grant cleanup failures.

A later failure does not reverse a completed File activation.
A failed write can leave partial contents.
Commit sequences have no transaction and no automatic retry.
Each HTTP request has its own invocation order.
The runtime does not specify an order across different requests.

Server construction stores its port and handler references without a listener.
An evaluated server commit creates a new listener.
Valid ports are integers from `0` through `65535`.
Port `0` lets the operating system select an available port.
An invalid port or a failed authorized listener operation produces `HTTP.ServerStartFailed`.
Its input record contains `port`.
The host capability contract controls the listen address and authorized ports.

### 23.7 HTTP Request and Response Processing

Each HTTP request starts a new invocation of the configured handler.
The request fields have the types in section 9.3.
The adapter validates request text as UTF-8 before handler entry.
The path contains the decoded URL path without the query.
The body contains bytes without implicit text decoding.

Incoming headers use nominal `HTTP.Headers`, including a byte-valued `host` entry.
Names use lowercase lexical order.
Repeated values keep their protocol order without comma joining.
Opaque header bytes do not require UTF-8 decoding.

| Boundary condition | Error kind |
| --- | --- |
| Invalid UTF-8 in request text | `HTTP.InvalidRequest` |
| Request body exceeds the host limit | `HTTP.RequestTooLarge` |
| Request body cannot be read completely | `HTTP.RequestReadFailed` |
| Invalid response status or body | `HTTP.InvalidResponse` |

Request errors contain available method and path bytes in `Error.input`.
Response errors contain the response fields in `Error.input`.
An uncaught Lo error from the request handler keeps its original kind and trace.
Each of these errors enters the mandatory adapter `onError` handler.

Before `onError` entry, the adapter adds one trace frame with an empty flow name.
Its input field `port` contains the type summary `Record{type: String}` with value `"Int"`.
Request errors and propagated handler errors use operation `HTTP.request`.
Response validation errors use operation `HTTP.respond`.
An error from a self-handling flow reaches the adapter only if that flow does not return a successful response.

Response status codes are integers from `200` through `599`.
Responses with status codes `204`, `205`, and `304` must have an empty body.
The response to `HEAD` omits body bytes on the connection.
Section 9.2 specifies explicit headers and the empty headers in convenience responses.
The HTTP transport can add protocol headers.

An invalid response from `onError` is a fatal host failure.
The adapter does not invoke `onError` again or construct a substitute response.
Host authorization failures and execution limits bypass Lo handlers.
The request handler and `onError` share one execution budget.

The host HTTP parser can reject malformed protocol input before a Lo request exists.
Such protocol rejections do not enter Lo handlers.
An unusable connection prevents delivery of an error response.
The compiler design specifies request limits, cancellation, startup, and shutdown for the reference CLI.


## 24. Numeric and Training Contracts

F002 through F007 implement Float arithmetic, CPU tensors, reverse-mode autodiff, Parameters, gradients, and optimizers.
F001 implements these operations in native executables.
Native artifacts implement these numeric and runtime contracts.
All operations in this section have neither host observations nor commit activation.
Device resource boundaries have a separate transitive effect summary.
F008 adds device resources and explicit transfers.
F013 and F014 implement Metal arithmetic and native Metal artifacts.
I002 records complete Metal training acceptance.
NVIDIA arithmetic, deferred execution, later precision work, and NVIDIA training remain pending under F009, F010, F011, and I001.

## 24.1 Binary64 Arithmetic

| Signature | Result |
| --- | --- |
| `Float.add(left: Float, right: Float) -> Float!` | Binary64 arithmetic. |
| `Float.sub(left: Float, right: Float) -> Float!` | Binary64 arithmetic. |
| `Float.mul(left: Float, right: Float) -> Float!` | Binary64 arithmetic. |
| `Float.div(left: Float, right: Float) -> Float!` | Binary64 arithmetic. |
| `Float.sqrt(value: Float) -> Float!` | Binary64 square root. |
| `Float.eq(left: Float, right: Float) -> Bool` | Numeric comparison, with equal positive and negative zero. |
| `Float.lt(left: Float, right: Float) -> Bool` | Numeric comparison, with equal positive and negative zero. |
| `Float.lte(left: Float, right: Float) -> Bool` | Numeric comparison, with equal positive and negative zero. |
| `Float.gt(left: Float, right: Float) -> Bool` | Numeric comparison, with equal positive and negative zero. |
| `Float.gte(left: Float, right: Float) -> Bool` | Numeric comparison, with equal positive and negative zero. |
| `Int.to_float(value: Int) -> Float!` | Nearest finite binary64 value. |
| `Float.to_int(value: Float) -> Int` | Exact integer after truncation toward zero. |
| `Float.to_string(value: Float) -> String` | Shortest round-trip decimal, with signed zero kept. |

Each arithmetic operation rounds separately with round-to-nearest, ties-to-even.
An implementation must not combine multiplication and addition into one rounding operation.
Underflow produces subnormal values or signed zero.
Nonfinite results produce `Numeric.NonFinite`.
Division by positive or negative zero produces `Numeric.DivideByZero`.
A negative square-root input produces `Numeric.Domain`.
The square root of negative zero is negative zero.

Int and Float operations require explicit conversion between their domains.
Integer arithmetic remains exact.
Float construction remains an identity operation on a finite Float input.
Float comparisons do not extend the comparable domains for maps or ranges.

## 24.2 Tensor Values and Shape Boundaries

`Tensor<FP32>` represents an immutable, contiguous, row-major array of finite FP32 values.
Its shape and device location are metadata, not type arguments.
`Tensor`, `Tensor<Int>`, and standalone `FP32` are invalid types.
`Device` is an immutable nominal descriptor.
The following tables use `T` to mean `Tensor<FP32>`.
This abbreviation is not a source type alias.

| Signature | Contract |
| --- | --- |
| `Device.new(selector: String) -> Device!` | Accept `cpu`, `cuda:0`, `cuda-sim:0`, or `metal:0`. |
| `Tensor.new(values: List<Float>, shape: List<Int>) -> T!` | Convert finite binary64 inputs to FP32 and construct a CPU tensor. |
| `Tensor.shape(value: T) -> List<Int>` | Return ordered dimensions. |
| `Tensor.rank(value: T) -> Int` | Return the number of dimensions. |
| `Tensor.dtype(value: T) -> String` | Return `fp32`. |
| `Tensor.device(value: T) -> Device` | Return the actual location descriptor. |
| `Tensor.to(value: T, device: Device) -> T!` | Transfer to the selected location with unchanged FP32 bits and shape. |
| `Tensor.to_float(value: T) -> Float!` | Convert one rank-zero element exactly to binary64. |
| `Tensor.values(value: T) -> List<Float>!` | Convert all elements exactly to binary64 in row-major order. |

Device construction validates the selector without device initialization.
An invalid selector produces `Device.InvalidSelector`.
The current software backend executes explicit transfers for `cuda-sim:0`.
Explicitly selected Metal artifacts execute transfers and synchronous FP32 computation for `metal:0`.
The standard compiler and software artifacts report `Device.Unavailable` for authorized Metal access.
Use `lo-metal build --device-backend metal` for a native Metal artifact on `darwin/arm64`.
The [native Metal contract](docs/native-metal.md) defines build inputs, metadata, and execution requirements.
Authorized `cuda:0` access produces `Device.Unavailable` until F009 supplies that backend.
Unsupported backend arithmetic produces `Device.UnsupportedOperation` before submission.

An empty shape has one element and rank zero.
A zero dimension makes the element count zero.
Every dimension must be nonnegative and fit a signed 64-bit integer.
For nonempty tensors, the dimension product must also fit a signed 64-bit integer.
Invalid dimensions, element-count overflow, and constructor count mismatch produce `Tensor.InvalidShape`.
FP32 conversion uses ties-to-even rounding and rejects nonfinite results with `Numeric.NonFinite`.

Known shape conflicts produce `check.tensor-shape` with a source span and expected and actual metadata.
Shape facts propagate through literals, bindings, records, projections, and named flow arguments and results.
The checker joins facts across Match branches.
General arithmetic and list callbacks can leave dimensions unknown.
Dynamic constructor and operation boundaries validate unknown shapes before output allocation.
CPU and Metal kernels consume the validated shapes and axes.

Reshape preserves the element count and row-major element order.
It can share immutable storage.
Transpose constructs a new row-major result.
All previous bindings retain their values after these operations.
No Lo operation exposes tensor storage identity or host pointers.

## 24.3 Tensor Operation Set

| Signature | Contract |
| --- | --- |
| `Tensor.add(left: T, right: T) -> T!` | Elementwise arithmetic with trailing-dimension broadcasting. |
| `Tensor.sub(left: T, right: T) -> T!` | Elementwise arithmetic with trailing-dimension broadcasting. |
| `Tensor.mul(left: T, right: T) -> T!` | Elementwise arithmetic with trailing-dimension broadcasting. |
| `Tensor.div(left: T, right: T) -> T!` | Elementwise arithmetic with trailing-dimension broadcasting. |
| `Tensor.sqrt(value: T) -> T!` | Elementwise square root. |
| `Tensor.relu(value: T) -> T!` | Keep positive inputs. Replace all other inputs with positive zero. |
| `Tensor.matmul(left: T, right: T) -> T!` | Multiply `[m,k]` by `[k,n]` to produce `[m,n]`. |
| `Tensor.broadcast(value: T, shape: List<Int>) -> T!` | Broadcast to exactly the requested shape. |
| `Tensor.reshape(value: T, shape: List<Int>) -> T!` | Change shape with the same element count. |
| `Tensor.transpose(value: T, axes: List<Int>) -> T!` | Permute every axis exactly once. |
| `Tensor.sum(value: T, axes: List<Int>) -> T!` | Sum selected axes and remove those dimensions. |
| `Tensor.mean(value: T, axes: List<Int>) -> T!` | Sum selected axes, then divide by the selected element count. |

Broadcast dimensions align from the right.
Missing leading dimensions have size one.
Aligned dimensions must be equal or have size one.
Size one can broadcast to zero.
Zero agrees only with zero or one.
Rank-zero tensors can broadcast to any supported shape.

Reduction axes must be unique, nonnegative, and strictly increasing.
An empty axis list preserves the shape and values, including signed zero.
Sum over an empty region returns positive zero.
Mean over an empty region produces `Tensor.EmptyReduction`, including when the output is empty.
Invalid axes produce `Tensor.InvalidShape`.
Incompatible shapes and invalid runtime rank for `Tensor.to_float` produce `Tensor.ShapeMismatch`.

Matrix multiplication requires rank-two operands.
A zero contracted dimension produces positive zeros.
Zero output dimensions produce an empty tensor.
Each dot product multiplies and then adds in increasing contracted-index order.
Reductions add elements in input row-major order, starting from positive zero.
Every multiplication, addition, division, and square root rounds separately to FP32.

Every numeric intermediate must remain finite.
Numeric failures use the error kinds in section 24.1.
The earliest failing row-major element determines the elementwise error index.
Failures stop dependent execution and preserve operation and source context.
No partial tensor result is published.

Mean squared error composes subtraction, elementwise multiplication, and mean.
The executable `examples/tensor_forward.lo` composes a two-layer ReLU network and returns rank-zero loss `3`.
F005 and F013 implement derivatives for these operations on CPU and Metal.
NVIDIA arithmetic remains pending under F009.
The `cuda-sim:0` backend supports transfers only.

The `metal-fp32` profile uses the same shapes, operations, logical charges, and finite-value checks.
It normalizes subnormal arithmetic operands and results to positive zero.
It also normalizes signed arithmetic zeros to positive zero.
Division and square-root domain checks apply after normalization.
An active square-root derivative rejects a normalized zero input.
Transfers, layout operations, constant construction, and empty-axis reductions preserve their input bits.
Matrix products and reductions use fixed traversal order, with no fused multiplication and addition.
Device tensors remain at their selected location until an explicit transfer.
The profile requires identical bits across repeated executions with the same build, device, system, and inputs.

## 24.4 Resource and Diagnostic Contracts

Tensor rank is at most eight.
Each dimension and each tensor element count is at most 1,000,000.
The host resource quotas in section 8.9 apply to expanded values and live value weight.
Tensor weight is `16 + 4*N + 8*rank + len(dtype) + len(selector)` bytes.
Device weight is `16 + len(selector)` bytes.
Containers count repeated tensor values repeatedly.

The runtime charges tensor work and checks result weight before output allocation.
Construction, conversion, elementwise operations, broadcast, and transpose add one step per output element.
Reduction adds one step per input element.
Mean also adds one step per output division.
An empty axis list keeps these logical charges even when storage is shared.
Matrix multiplication adds `2*m*n*k` steps.
Reshape and metadata add no element steps.

Host budget failures produce `runtime.limit` and bypass Lo handlers.
Host cancellation produces `runtime.cancelled` and bypasses Lo handlers.
Neither condition causes tensor truncation.
The compiler design owns allocation accounting and the inspection schema.

Tensor diagnostics replace tensor contents with metadata records.
The fields are `tensor_type: String`, `dtype: String`, `shape: List<Int>`, and `device: String`.
The same transformation applies inside lists, maps, records, and fallible values.
These records retain no tensor storage.
Public tensor results contain complete row-major data under the compiler design serialization contract.

## 24.5 Reverse-mode Autodiff and Backpropagation

`Autodiff.grad(targets, context..., Loss)` returns `Record{value: Tensor<FP32>, gradients: R}!`.
`R` is a nonempty exact record whose fields all have type `Tensor<FP32>`.
`Loss` is a named flow with signature `(context..., R) -> Tensor<FP32>!`.
A total loss flow with the same successful output type is also valid.
Arguments are positional.
The loss receives context first and the selected record last.

The loss must return a rank-zero tensor.
A known positive rank produces `check.autodiff-loss` before execution.
An unknown positive rank produces `Autodiff.InvalidLoss` before reverse evaluation.
Context values are constants for differentiation, even when they share storage with selected fields.
Each selected field has an independent gradient accumulator.
Disconnected fields receive positive-zero tensors with the original shape.

The loss graph permits these source constructs:

- Tensor operations in the VJP table below, tensor metadata operations, and `Autodiff.stop`.
- Literals, record construction, record projection, `List.new`, and `Int.new`.
- Total integer `Math` operations.
- Calls to named helpers within this same subset.

The checker rejects unsupported operations with `check.autodiff-unsupported` and the originating source span.
Restrictions apply to all eager bindings and all indirect calls.
Boundary reads, commits, tensor construction, host numeric observation, and device transfers are unsupported.
Match branches, list callbacks, self-handling flows, nested gradients, Float arithmetic, and optimizer operations are unsupported.
An outer flow can handle the final gradient failure.

| Forward operation | Contribution from output gradient `g` |
| --- | --- |
| `add(a,b)` | `g` for each operand. |
| `sub(a,b)` | `g` for `a`, and `-g` for `b`. |
| `mul(a,b)` | `g*b` for `a`, and `g*a` for `b`. |
| `div(a,b)` | `g/b` for `a`, and `-(g/b)*(a/b)` for `b`, in that order. |
| `sqrt(a)` | `g/(2*sqrt(a))`. |
| `relu(a)` | `g` where `a > 0`, otherwise positive zero. |
| `matmul(A,B)` | `matmul(g,transpose(B))` and `matmul(transpose(A),g)`. |
| `broadcast(a)` | Sum across repeated and added dimensions, then restore the input shape. |
| `reshape(a)` | Restore the input shape. |
| `transpose(a,axes)` | Apply the inverse permutation. |
| `sum(a,axes)` | Insert size-one dimensions, then broadcast to the input shape. |
| `mean(a,axes)` | Divide by the reduced count, then apply the sum rule. |

Binary elementwise rules reduce broadcast contributions to each operand shape.
ReLU has a zero subgradient at zero.
An active square-root input equal to zero produces `Autodiff.UndefinedDerivative`.
An unused derivative path does not produce this error.
Forward operations on unused bindings still execute and can fail.

The reverse pass uses reverse stable forward order.
Operand contributions use increasing operand-index order.
Each dependency edge contributes once, including both edges of `Tensor.mul(x,x)`.
Each selected accumulator starts at positive zero.
All generated arithmetic uses the FP32 rules in section 24.3.
Generated results and primitive work receive the resource charges in section 24.4.

The derivative plan permits at most 100,000 expression visits, 100,000 nodes, and 256 active helper invocations.
An exceeded compiler bound produces `check.autodiff-limit`.
Saved tensor storage has a 32 MiB tape limit.
Shared views count their storage once.
The host resource quotas in section 8.9 also apply.
The tape belongs to one gradient call and becomes unreachable after success, failure, or cancellation.
No failure publishes a partial loss or gradient record.

## 24.6 Parameters and Gradient Lifecycle

`R` has the exact tensor record contract from section 24.5.
Each field name identifies one Parameter within that record schema.
Field names use lexicographic order for schema checks and diagnostics.
Two fields remain separate Parameters when their values or private storage are equal.
Repeated use of one field accumulates contributions into that field's gradient.

| Signature | Contract |
| --- | --- |
| `Parameters.new(values: R) -> Parameters<R>!` | Construct immutable Parameters. |
| `Parameters.values(parameters: Parameters<R>) -> R` | Return the exact tensor record. |
| `Gradients.new(parameters: Parameters<R>, values: R) -> Gradients<R>!` | Validate the gradient schema. |
| `Gradients.values(gradients: Gradients<R>) -> R` | Return the exact tensor record. |
| `Gradients.zero(parameters: Parameters<R>) -> Gradients<R>!` | Construct positive-zero gradients. |
| `Gradients.add(left: Gradients<R>, right: Gradients<R>) -> Gradients<R>!` | Add matching fields in FP32. |
| `Gradients.scale(gradients: Gradients<R>, factor: Float) -> Gradients<R>!` | Convert the factor to FP32 once, then multiply each field. |
| `Autodiff.stop(value: Tensor<FP32>) -> Tensor<FP32>` | Preserve the value and remove its derivative path. |

Constructors require a nonempty record with exact keys and FP32 tensor fields.
Each tensor record requires one shared device location.
Gradient construction and addition validate each shape before numeric work.
A metadata conflict produces `Gradient.SchemaMismatch`.
The checker rejects missing keys, additional keys, duplicate keys, and incompatible field types.
FP32 scale conversion and arithmetic retain the numeric failures from section 24.1.

Reset means construction of a new `Gradients.zero` value.
Earlier Parameters and gradients remain unchanged.
Named flows and `List.fold` carry these values explicitly.
There is no hidden Parameter registry or mutable gradient accumulator.

For a mean loss, multiply each microbatch gradient by its example count divided by the complete batch count.
Add the scaled gradients in microbatch source order.
An empty complete batch is invalid.
The complete-batch comparison uses absolute tolerance `1e-6` and relative tolerance `1e-5`.
Different reduction groups need not produce identical bits.

Parameters and gradients have 16 bytes of wrapper weight plus their exact record weight.
Their JSON `value` is an object of named, typed tensors.
Error snapshots replace their tensor fields with the metadata records in section 24.4.

## 24.7 SGD and AdamW

| Signature | Contract |
| --- | --- |
| `Optimizer.SGD.Config.new(learning_rate: Float) -> Optimizer.SGD.Config!` | Validate the FP32 rate. |
| `Optimizer.AdamW.Config.new(learning_rate: Float, beta1: Float, beta2: Float, epsilon: Float, weight_decay: Float) -> Optimizer.AdamW.Config!` | Validate all FP32 config fields. |
| `Optimizer.SGD.State.new(parameters: Parameters<R>, config: Optimizer.SGD.Config) -> Optimizer.SGD.State<R>!` | Construct state at step zero. |
| `Optimizer.AdamW.State.new(parameters: Parameters<R>, config: Optimizer.AdamW.Config) -> Optimizer.AdamW.State<R>!` | Construct state with zero moments and unit beta powers. |
| `Optimizer.SGD.step(state: Optimizer.SGD.State<R>, gradients: Gradients<R>) -> Optimizer.SGD.State<R>!` | Return the next SGD state. |
| `Optimizer.AdamW.step(state: Optimizer.AdamW.State<R>, gradients: Gradients<R>) -> Optimizer.AdamW.State<R>!` | Return the next AdamW state. |

Config constructors convert each field to FP32 once, then validate the converted values.
The learning rate and epsilon must be positive.
Each beta must be in `[0,1)`.
Weight decay must be nonnegative.
The product of learning rate and weight decay must be finite FP32.
Invalid config produces `Optimizer.InvalidConfig`, including overflow, underflow to zero, and betas rounded to one.

State exposes only `parameters: Parameters<R>` and `step: Int` through source projection.
SGD stores its immutable config.
AdamW also stores first and second moment records and rank-zero beta-power tensors.
JSON contains the complete state, including these private fields.
Config fields use typed Float values equal to the validated FP32 values.

SGD applies `p_next = sub(p, mul(rate, g))` to each field.
It has no momentum or weight decay.
AdamW uses this arithmetic order for each field:

```text
m_next = add(mul(beta1, m), mul(sub(1, beta1), g))
v_next = add(mul(beta2, v), mul(sub(1, beta2), mul(g, g)))
b1power_next = mul(b1power, beta1)
b2power_next = mul(b2power, beta2)
m_hat = div(m_next, sub(1, b1power_next))
v_hat = div(v_next, sub(1, b2power_next))
decayed = sub(p, mul(mul(rate, weight_decay), p))
update = mul(rate, div(m_hat, add(sqrt(v_hat), epsilon)))
p_next = sub(decayed, update)
step_next = step + 1
```

Beta powers advance once per step and apply to every field.
Every arithmetic operation rounds to FP32.
Epsilon is outside the square root.
Weight decay applies to all fields and is separate from moment calculations.
The optimizer square root is ordinary arithmetic and permits zero moments.

Each step validates the complete gradient schema before numeric work.
The next state retains the same keys and shapes.
Earlier Parameters, gradients, and states remain unchanged after success or failure.
No failure publishes a partial state or permits a dependent commit.
The step count increases only in the returned successful state.
`List.fold` supplies each update with the previous returned state.

Live AdamW moments and beta powers have a 32 MiB limit.
Generated primitives receive the work and value charges in section 24.4.
Config and state weights add 16 bytes to their complete exact record weights.
Diagnostic snapshots retain metadata for nested tensors and optimizer fields.


## 24.8 Device Resources and Explicit Transfers

`Tensor.to` requires an exact host grant for every non-CPU location it uses.
The CLI accepts one non-CPU grant with `run` or `serve`.
Use `--allow-device cuda:0`, `--allow-device cuda-sim:0`, or `--allow-device metal:0` for the selected backend.
CPU operations require no device grant.
A duplicate grant or unsupported selector produces `cli.invalid-invocation` with exit status 2.
Authorization denial produces `runtime.capability-denied` before device initialization, allocation, or transfer.
Authorization does not change the source selector.

Each run or HTTP request has a separate device session and its allocation receipts.
The session initializes its backend at first authorized access.
Transfers complete before execution continues.
A transfer keeps its source allocation live until completion.
Same-location transfers share the original immutable storage without a copy.

Authorization checks occur before location checks.
The CLI grant permits only one non-CPU selector per invocation.
A request for another non-CPU selector produces `runtime.capability-denied`.
The transfer boundary rejects different non-CPU locations with `Tensor.DeviceMismatch` after authorization.
Tensor arithmetic also requires operands at the same location and otherwise produces `Tensor.DeviceMismatch`.
`Device.Unavailable`, `Device.AllocationFailed`, and `Device.TransferFailed` are recoverable errors.
An unsupported device profile produces `Device.UnsupportedProfile`.
Metal library or pipeline creation can produce `Device.LibraryFailed`.
Computation command construction failures produce `Device.ExecutionFailed`.
A failed submitted Metal command makes its session unusable.
An unusable session produces `Device.Lost` and rejects subsequent device resource access without submission.
CPU error handling and resource cleanup remain available after device loss.
Cancellation remains a host diagnostic when a device boundary also reports a failure.
A failed transfer publishes no output tensor.

`Tensor.values` and `Tensor.to_float` require CPU data and otherwise produce `Tensor.HostObservationRequired`.
CLI publication recursively requires CPU tensors in records, lists, maps, Parameters, gradients, and optimizer state.
A device tensor at publication produces `runtime.tensor-publication` with exit status 2 before any result bytes.
Error snapshots contain tensor metadata and never cause numeric downloads.

The live resource ledger counts each backing allocation once at its actual reserved size.
Tensor views share one receipt, but expanded value weight still counts each occurrence.
The total limit is 64 MiB per invocation across CPU and device storage.

Tape storage and optimizer moments each have a 32 MiB limit within that total.
The optimizer limit includes beta powers.
Library workspace has a 16 MiB limit within the total.
A resource budget failure produces `runtime.limit` outside Lo handlers.
Transfers charge one logical step per copied element.

Flow exits release temporary allocations.
Callback loops release superseded state and keep output values that remain reachable.
Success, failure, and cancellation close the invocation's remaining receipts and backend.
A cleanup failure prevents successful result publication.
The [device resource contract](docs/device-resources.md) defines the backend interface and validation evidence.
The [Metal transfer contract](docs/metal-transfers.md) defines the current Metal build and storage.
The [Metal arithmetic contract](docs/metal-arithmetic.md) defines `metal-fp32`, operation support, and computation evidence.

## 24.9 Model Checkpoints and Training-state Transfers

The [checkpoint contract](docs/model-checkpoints.md) defines canonical bytes, schema checks, limits, and execution examples.
The operations below support Parameters and complete SGD or AdamW state.
`R` is a nonempty exact record of FP32 tensors.
`T` is one of these three supported container types, inferred from the value or checkpoint template.

| Operation | Behavior |
| --- | --- |
| `Checkpoint.encode(value: T) -> Bytes!` | Encode a CPU value as canonical typed JSON bytes. |
| `Checkpoint.decode(data: Bytes, template: T) -> T!` | Validate the checkpoint against a CPU template and restore its complete value. |
| `Parameters.to(parameters: Parameters<R>, device: Device) -> Parameters<R>!` | Transfer all Parameter tensors explicitly. |
| `Optimizer.SGD.State.to(state: Optimizer.SGD.State<R>, device: Device) -> Optimizer.SGD.State<R>!` | Transfer all state tensors and keep configuration and step count. |
| `Optimizer.AdamW.State.to(state: Optimizer.AdamW.State<R>, device: Device) -> Optimizer.AdamW.State<R>!` | Transfer Parameters, moments, and beta powers with configuration and step count unchanged. |

The template supplies types, field names, and shapes.
The checkpoint supplies all numeric values, configuration, and optimizer history.
Decoding returns CPU tensors and does not select a compute device.
Encoding and decoding reject device tensors with `Tensor.HostObservationRequired`.
The transfer operations obey section 24.8, including authorization and cleanup.

`Checkpoint.InvalidData` reports malformed, invalid, or noncanonical data.
`Checkpoint.SchemaMismatch` reports incompatible types, fields, dtypes, devices, shapes, or element counts.
Duplicate keys, unknown fields, trailing data, and alternative numeric encodings are invalid.
Encoded bytes remain subject to the configured value-byte quota.
All operations consume the current execution and resource budgets.

The checkpoint operations do not access files.
Use `File.read` to obtain bytes.
Construct a `File.Write` target and commit it to persist those bytes.
The codec operations are pure, fallible, and outside the differentiable subset.
An unresolved failure prevents later observable effects.
