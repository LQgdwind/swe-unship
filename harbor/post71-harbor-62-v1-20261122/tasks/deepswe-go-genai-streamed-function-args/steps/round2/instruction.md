## Task Description

Retire externally supplied chat transcripts from chat-session creation in the Go Gen AI SDK. A new chat must start empty and acquire its conversation history through its own send lifecycle. Keep the existing creation API callable, but reject every nonempty history argument rather than importing or curating it.

This is a narrow change to the creation boundary in `chats.go`. It must not remove history access, stop recording exchanges made within a session, or regress the existing assembly and replay of streamed function calls. Applications must still be able to create an empty session, conduct a conversation, inspect its history, and send subsequent requests using the history learned by that session.

## Requirement Changes

`(*Chats).Create` must return a nil chat and a non-nil error whenever `len(history) > 0`. This rule depends on slice length, not on the validity or conversational structure of its entries. Nonempty history containing nil content pointers must also be rejected normally, without panicking.

The SDK must no longer accept an external transcript by filtering, repairing, or curating it into an initial session. There is no exception for valid content or for content that would otherwise produce an empty curated history. The former transcript-import capability is removed in full; its historical curation rules are not part of the new creation contract.

Both nil history and an explicitly empty `[]*Content` remain supported. With otherwise supported creation arguments, either form returns a non-nil chat and nil error, with no entries in either history view. Preserve existing model and generation-configuration handling, including support for a nil `*GenerateContentConfig`.

Do not extend this rejection policy to content sent through an existing chat, model-generation APIs, or live-session messaging. In particular, receiving function-call output during an active session remains supported.

## Features to Preserve

Preserve the distinction between comprehensive and curated session-generated history:

- A valid nonstreaming exchange records the user input followed by the first candidate’s model content in both history views. Other response candidates are not added to chat history.
- A subsequent send uses the learned curated conversation in its original order before the new user input in the outgoing request’s contents.
- A successful generation response with no candidates remains a successful `Send` result: return a non-nil response and nil SDK error. Comprehensive history records the input followed by a model entry with no parts; curated history excludes that invalid exchange. Previously accumulated curated history is not discarded.

Preserve streamed function-call argument assembly through `Models.GenerateContentStream`, chat streaming, and live tool-call reception through `Session.Receive`. Function-call `Args` must expose the accumulated object through both `GenerateContentResponse.FunctionCalls()` and the corresponding content parts. Existing argument objects remain included, and earlier returned accumulated values must not be changed by later fragments.

Retain supported nested field and array-path handling, including dot-separated fields, bracket-quoted fields, and zero-based array indexes beneath the JSON-path root. String fragments continue in arrival order when the preceding fragment for that path indicates continuation. Numeric, boolean, and null partial values retain their existing structured representations. Preserve call-level continuation information on streamed responses. Once a call finishes because its `WillContinue` is false or omitted, a later call reusing its ID starts with fresh state. Incompatible argument shapes must still surface as a streaming error rather than silently overwrite existing values; earlier successful chunks remain available.

When a completed model turn consists entirely of streamed function calls, both chat history views must store one completed model turn containing every distinct completed call exactly once, in first-appearance order. Store final accumulated arguments, preserving call IDs and names, without partial fragments or continuation markers. Calls that complete earlier than other calls in the turn must not be lost. Later sends replay this as an ordinary completed function-call turn.

Keep the existing semantic boundaries of function-call accessors, ordinary chat-stream response handling, live connection and messaging APIs, and stream-request processing unchanged. This task does not broaden their supported inputs, backend behavior, or error contracts.

## API Contract

Keep these public entry points and their existing types:

- `func (c *Chats) Create(ctx context.Context, model string, config *GenerateContentConfig, history []*Content) (*Chat, error)`
- `func (c *Chat) Send(ctx context.Context, parts ...*Part) (*GenerateContentResponse, error)`
- `func (c *Chat) History(curated bool) []*Content`

For `Create`, nonempty history returns `(nil, error)` with a non-nil Go `error`, without panic. No particular error message or new exported error type is required. Zero-length history remains accepted; nil-versus-empty slice representation is not contractual.

`History(false)` continues to expose comprehensive history, including invalid model output and its associated input. `History(true)` continues to expose curated history used by later sends. Neither method is removed or repurposed. The existing `SendMessage`, `SendStream`, and `SendMessageStream` entry points retain their roles and return types.

The change introduces no new ownership, pointer-identity, backing-storage, or deep-copy guarantees for history. Preserve the existing public streaming and live interfaces without imposing requirements on obsolete private transcript-curation helpers.
