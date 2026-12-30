## Task Description

Retire callback-backed environment resolution in Anko while retaining explicit bindings, ordinary lexical scope, and the existing typed-binding functionality. Environment value reads, type lookup, and address acquisition must no longer execute host-supplied lookup callbacks.

Keep `ExternalLookup` and `Env.SetExternalLookup` source-compatible so existing callers can continue registering providers while migrating to explicit registrations. Registration becomes inert for environment resolution. This change belongs at the public `Env` boundary, not only in VM expression handling or a particular environment-construction path.

## Requirement Changes

`Env.Get`, `Env.GetValue`, `Env.Type`, and `Env.Addr` must not invoke either method of a registered external provider. This applies whether a provider could successfully resolve the requested name or would reject it. Returning an error after calling a provider does not satisfy the requirement.

- Value names available only through a provider must produce non-nil errors from both `Get` and `GetValue`.
- Custom type names available only through a provider, with no explicit registration or built-in definition, must produce non-nil errors from `Type`.
- `Addr` must reject names available only through a provider, even when the provider could return addressable host storage. It must not expose or modify that storage.
- Missing names must produce non-nil errors without consulting providers. Built-in type fallback must also succeed without consulting providers.

Resolution must use explicit registrations in the current scope and then ordinary ancestor lookup. A provider registered on a child cannot override an explicitly registered ancestor value or type. Address lookup must likewise target explicitly bound ancestor storage rather than conflicting provider storage; mutation through a successfully returned address must affect the explicit binding, not provider-owned storage.

Parent traversal must not activate providers registered on ancestors. `Copy` and `DeepCopy` must not restore callback-backed resolution, including value reads, custom type lookup through recursively copied ancestors, and address acquisition. Provider-only addresses remain unavailable through copies, and the corresponding host storage remains unchanged.

## Features to Preserve

Preserve explicit local value registration, reads, and assignment through the existing `Define`, `DefineValue`, `Get`, `GetValue`, `Set`, and `SetValue` APIs. A conflicting provider registration must not affect reading or updating an explicit local binding. Preserve explicit custom type registration, built-in type lookup, and ancestor lookup of explicit values and types.

`Addr` must continue returning an address for an explicitly bound addressable value, permitting mutation of its host storage. An explicitly bound unaddressable value must continue producing a non-nil error. `Copy` must retain explicit current-scope values and types for ordinary reads, and `DeepCopy` must retain explicit ancestor registrations for ordinary reads. These boundaries do not require deep cloning arbitrary host objects or a particular internal storage identity.

Keep the existing typed-binding behavior and declaration syntax unchanged:

- Typed declarations support initialized and uninitialized bindings and multiple names. Uninitialized typed variables receive their Go zero values, including nil zero values for applicable composite types.
- With `vm.Options.TypedBindings` enabled, declarations and subsequent assignments enforce declared type constraints without implicit conversion. Preserve enforcement across lexical scopes, closures, functions, modules, branches, loops, and other existing control flow, including supported compound assignments and increments or decrements.
- With `TypedBindings` disabled, typed syntax still parses and executes, but assignments remain dynamic. The option defaults to false. Untyped declarations remain dynamic regardless of the option.
- Each `var` declaration establishes a new binding without inheriting a previous constraint. Local shadowing must not incorrectly apply an ancestor's constraint or change the shadowed ancestor binding. The blank identifier `_` remains exempt from constraint checking.
- Preserve interface compatibility, composite typed values, and the existing expansion of a single slice or array initializer across multiple declared names. Numeric literals retain their existing `int64` and `float64` defaults.
- Nil remains valid for interface, slice, map, pointer, and channel bindings and invalid for primitive typed bindings. Preserve typed-binding rejection and diagnostic requirements; the execution result accompanying a typed-binding error is unspecified.

Do not change unrelated environment or VM APIs or typed declaration parsing as part of retiring external lookup.

## API Contract

Retain the exported `ExternalLookup` interface with methods `Get(string) (reflect.Value, error)` and `Type(string) (reflect.Type, error)`. Retain `func (e *Env) SetExternalLookup(externalLookup ExternalLookup)` with no return value. Callers implementing both interface methods must remain able to register their provider, but registration has no effect on the resolution operations described above.

Keep these resolution signatures unchanged:

- `func (e *Env) Get(symbol string) (interface{}, error)`
- `func (e *Env) GetValue(symbol string) (reflect.Value, error)`
- `func (e *Env) Type(symbol string) (reflect.Type, error)`
- `func (e *Env) Addr(symbol string) (reflect.Value, error)`

Successful explicit lookups return their existing value, reflected value, type, or address with a nil error. Explicit registrations take precedence according to lexical scope; type lookup retains built-in fallback after explicit scope lookup. Provider-only and otherwise unresolved names return non-nil errors. This retirement introduces no required exported error type, exact lookup-error wording, or prescribed representation for the value returned alongside a lookup error.

Retain `Env.NewEnv() *Env`, `Env.Copy() *Env`, and `Env.DeepCopy() *Env` and their explicit-binding boundaries. No particular internal provider field, provider retention, or copy representation is required.

Typed-binding mismatch and invalid nil-assignment messages must continue containing `type error`, the variable name, source type, and declared target type. Nil sources appear as `<nil>`, and type names use reflected Go names. Unknown declared types return errors containing `unknown type` or `undefined type`. Failed typed assignments must be rejected. The original task does not prescribe the execution result accompanying a typed-binding error, and this retirement likewise imposes no representation for that accompanying result.
