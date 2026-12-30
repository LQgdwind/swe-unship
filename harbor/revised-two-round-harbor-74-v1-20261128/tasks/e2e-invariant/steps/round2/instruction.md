## Task Description

Update `invariant` so its local analyzer remains a runtime guardrail for agent conversations, executed tool calls, and tool outputs rather than a scanner for advertised MCP tool definitions. Complete the deferred IPL ternary-expression evaluation capability while retiring the separate raw tool-catalog ingestion path.

These changes are independent: ternary evaluation must work on supported runtime traces, while catalog wrappers must become invalid input. Apart from restoring ternary evaluation and retiring catalog ingestion, preserve the original package functionality, public interfaces, and behavior. This is not a redesign of IPL parsing, source-range tracking, sandboxing, monitoring, or executed-tool analysis.

## Requirement Changes

Implement IPL conditional expressions of the form `EXPR1 if COND else EXPR2`. Evaluate the condition for each bound rule assignment and return the value of the selected branch. Evaluate only the selected branch, retaining the evaluator’s existing handling of unresolved values. Conditional expressions must work as Boolean rule conditions, as derived numeric or string values used in subsequent expressions or violation arguments, and inside nested conditional expressions. They must behave consistently in synchronous and asynchronous local analysis and when conditions inspect executed tool-call arguments. Preserve the existing grammar and AST interfaces for this syntax.

Retire raw MCP tool-catalog ingestion. A catalog wrapper is an event dictionary containing `tools: list[tool_definition]` and neither `role` nor `type`. Tool definitions in this format supply `name`, `description`, and a JSON-Schema-like `inputSchema`.

- `Input(trace)` must reject a catalog wrapper with the existing `InvariantInputValidationError`. This includes populated catalogs, an empty `tools` list, and definitions containing nested object or array schemas.
- `LocalPolicy.analyze(...)` and `LocalPolicy.a_analyze(...)` must propagate that input-validation exception, including when `raise_unhandled=False`. Do not convert it into a policy violation or an empty successful analysis result.
- A trace containing a catalog wrapper among otherwise valid messages must fail analysis as invalid input. Do not silently skip the wrapper or return partial results from the valid portion of the trace.

Catalog ingestion must no longer produce `Tool` events or catalog-derived `ToolParameter` trees. Consequently, policies must no longer obtain catalog definitions by matching `Tool` objects or select catalog-derived parameters through expressions such as `(p: ToolParameter) in t.inputSchema`.

This retirement includes parameter materialization from catalog schemas: parameter-level `required` flags, recursively parsed object properties, recursively parsed array items, and propagated enum values. It does not remove similarly named fields from executed-call arguments or forbid policies from inspecting those arguments.

Keep the retirement limited to this catalog-wrapper input path. It does not establish new behavior for `RemotePolicy` or direct construction of `Tool` and `ToolParameter` objects, and it does not require removing those public node types.

## Features to Preserve

Preserve supported non-catalog input parsing and runtime analysis:

- Assistant messages remain `Message` objects. Executed calls nested in `message.tool_calls` remain accessible there and are not additionally promoted into `Input.data`. JSON-string arguments on nested executed calls must continue to decode into dictionaries.
- Tool-role messages remain `ToolOutput` objects. Outputs with a `tool_call_id` matching a previously seen call retain that association, and the IPL `tool_call(out)` helper must still expose the originating call and its function information.
- Bare top-level executed function-call events remain supported as `ToolCall` objects in `Input.data`, including calls supplied with dictionary arguments. Do not confuse these executed events with catalog definitions.
- Chunked message content retains text and image handling. Substring membership and `text(msg.content)` subselects must continue to work in ordinary policies.
- Existing malformed-event validation remains in place. An unrecognized event dictionary with no `role`, `type`, or `tools` key must still raise `InvariantInputValidationError`.
- `Tool` and `ToolParameter` remain importable from `invariant.analyzer.runtime.nodes`.

Preserve all other original functionality outside the retired catalog-ingestion behavior. This includes parser and AST APIs, type infrastructure, non-ternary IPL evaluation, predicates, quantifiers, derived variables, flow analysis, policy parameters, violation construction, source ranges, masking, trace-builder helpers, standard-library helpers, sandbox restrictions, and monitoring and incremental-analysis behavior. Adding ternaries must not disrupt these existing paths.

## API Contract

Keep the package importable as `invariant` and retain these public entry points:

- `Input(trace)` from `invariant.analyzer.runtime.input`, exposing parsed supported top-level events through `.data` and retaining the existing dataflow interface.
- `InvariantInputValidationError` from `invariant.analyzer.runtime.runtime_errors`.
- `LocalPolicy` from `invariant.analyzer`, supporting `LocalPolicy.from_string(text, path=None, optimize=False, symbol_table=None)`.
- `policy.analyze(trace, raise_unhandled=False, **policy_parameters)` and `await policy.a_analyze(trace, raise_unhandled=False, **policy_parameters)`.
- `Message`, `ToolCall`, `ToolOutput`, `Tool`, and `ToolParameter` from `invariant.analyzer.runtime.nodes`.

These are supported public call forms, not new requirements for exact reflection signatures. Continue honoring the existing `LOCAL_POLICY=1` import-time selection so local policy analysis does not require a remote service.

For valid supported traces, synchronous and asynchronous analysis must continue returning equivalent `AnalysisResult` objects with the existing `.errors` interface. A ternary returns its selected expression’s value rather than coercing every result to Boolean; that value must remain usable in later conditions, calculations, and `PolicyViolation` arguments. For catalog-containing traces, both analysis entry points must instead raise `InvariantInputValidationError` without returning a successful result. No exact exception message or particular warning behavior is required.

Keep ordinary executed-call analysis usable after the retirement, including matching calls by function name and arguments and resolving outputs through `tool_call(out)`. Catalog rejection must not become a broader rejection of runtime tool activity.
