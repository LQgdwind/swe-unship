## Task Description

Extend the existing agent framework with explicit per-run model precedence, and retire in-process execution of registered function-tool bodies while retaining function tools as declarations. Supplying a model for an individual run must replace the agent's configured default for that run without changing subsequent runs. Offering an application function's schema must no longer authorize executing its Python body.

The function-tool change concerns offered, registered tools processed during `Agent.run_sync` with schema-valid arguments represented as mappings or JSON-encoded mappings. Preserve registration, model-generated calls, conversation continuation, and structured-output tools. Do not introduce new retirement guarantees for invalid arguments, unknown tool names, additional execution APIs, or other end strategies.

## Requirement Changes

Implement explicit model precedence for both `Agent.run_sync(..., model=...)` and `await Agent.run(..., model=...)`. When an agent has a configured default and the caller supplies another model, use the supplied model throughout that run. All requests, including structured-output requests and output-validation retries, must reach it rather than the configured default. Preserve response model-name attribution and normal prompt, history, dependency, and model-settings handling. A later run without an explicit model must still use the configured default. Agents with no configured default must continue accepting a run-time model.

For each registered function-tool call within the retirement boundary, do not invoke its Python body. Instead, produce one `ToolReturnPart` with `tool_name` equal to the called tool's name and `content` exactly `Function tool execution is disabled.` This is a replacement tool result, not an exception, a `RetryPromptPart`, or the application's successful return value.

Record that result in message history and pass it to the next model request when the exchange continues. A model that requests a function tool and then returns ordinary text must still complete normally with that text as the run output.

Apply this behavior to plain tools registered with `@agent.tool_plain` and context-receiving tools registered with `@agent.tool`. Passing dependencies through `deps=...` must not cause a context-tool body to run or consume them.

Keep `TestModel` selection independent of execution:

- Default `call_tools='all'` still emits calls for the offered function tools, each receiving its own disabled return without body execution.
- An explicit list restricts calls to those names. Do not manufacture calls or returns for unselected tools.
- An explicit empty list remains available for declaration-only runs.

Retry configuration must not re-enable execution. A body that would raise `ModelRetry` is never entered and therefore cannot cause retry feedback, automatic re-issuance, or body-driven recovery. Its otherwise valid call receives the disabled result.

For a response containing both a valid structured-output call and an accompanying function call, `end_strategy='exhaustive'` must retain the parsed final output and record the function's disabled return without its side effects. Output tools must not receive the disabled-function result. With `end_strategy='early'`, including when omitted, preserve skipping extra function calls once a valid final result is available; no particular skipped-result text is required.

## Features to Preserve

Keep tool declarations available independently of execution. Required string and integer parameters retain their JSON schema types and required names. Parameters with defaults remain declared but are not required. Preserve tool names, descriptions, and introspection through `TestModel.last_model_request_parameters.function_tools`. Async prepare callbacks still receive the run context and tool definition; returning `None` excludes the tool from the offered list without executing its body.

Preserve selected `ToolCallPart` messages and appropriately typed required arguments. Required strings remain strings, and required integers remain integers rather than booleans. Arguments may be mappings or JSON strings; exact synthesized values are not contractual. No function-body execution order or particular generated summary-text format is required.

Preserve BaseModel structured output and matching union-variant selection. Output-validator recovery remains separate from retired function-body retries: a validator receiving `RunContext` and the output can raise `ModelRetry`, cause another model request, and accept a corrected output. This also works with an explicitly selected replacement model.

Preserve model-settings propagation to `FunctionModel`. Run-level mapping values override matching agent-level values while retaining other agent keys. Keep `merge_model_settings(base, override)`, including returning `None` when both arguments are `None`.

Retain ordinary synchronous and asynchronous text runs, static and decorated system prompts, and dependency access from system-prompt callbacks. Preserve message capture, ordered conversation history reaching subsequent model requests, and the distinction between complete history and the current run's new messages. Keep usage tracking, response-token limits, and the error for running without a model.

Leave `format_as_xml` and the companion `pydantic_graph` APIs unchanged, including node execution with state and dependencies, branching, loops, Mermaid transitions, and terminal in-memory persistence snapshots. These changes do not expand those APIs.

## API Contract

Keep the existing entry points and return shape. `Agent.run_sync(prompt, deps=..., message_history=..., model=..., model_settings=..., usage_limits=...)` and asynchronous `Agent.run(...)` return an `AgentRunResult` exposing `.output`, `.all_messages()`, `.new_messages()`, and `.usage`. Full history retains model calls and replacement tool results; new messages contain only the current run's tail, excluding supplied prior history.

`FunctionModel` continues receiving conversation messages and `AgentInfo`, including offered `function_tools`, separate `output_tools`, and mapping-style `model_settings`. Its model callback remains executable: it is not a registered application function-tool body covered by retirement.

`TestModel(custom_output_text=...)` and `TestModel(custom_output_args=...)` retain their text and structured-output roles. Its configured model name appears on produced `ModelResponse` objects, defaulting to `test` when omitted.

`UsageLimits.request_limit` remains a pre-request guard. A disabled function result does not bypass it: when continuation would exceed the request cap, raise `UsageLimitExceeded` before invoking the model again. Continue counting response usage and enforcing response-token caps; a zero response-token budget raises when a response contributes positive response-token usage.

Keep `UserError` for running without a model. Do not replace retained errors with the disabled-function message. Conversely, schema-valid registered function calls within the retirement boundary must yield the specified `ToolReturnPart`, not raise an execution-disabled error.
