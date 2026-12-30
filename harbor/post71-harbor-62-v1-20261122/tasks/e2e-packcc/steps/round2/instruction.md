## Task Description

Make PackCC markers an integer-only parsing-state facility. Retire string-valued marker operations and marker-based string matching at the grammar-to-parser generation boundary, while keeping integer markers and existing text-processing facilities usable.

PackCC reads PEG grammars and emits a C source/header pair. This change concerns the public grammar accepted by the packcc CLI, not a prescribed internal representation. Captures and capture back-references remain available for local text matching. Do not introduce a replacement cross-rule string-state API or change unrelated parser behavior.

## Requirement Changes

For otherwise valid grammars declaring the affected marker through %marker, reject these executable constructs during generation:

- @name.set_string(s) and @name.append_string(s) in positive or negative programmable predicates.
- @name.get_string() in either programmable-predicate form, regular actions, or error actions.
- A declared marker used as a grammar pattern directly, beneath positive lookahead, or beneath negative lookahead.

This boundary applies throughout the grammar, including unreferenced rules. Eliminating an unused rule must not conceal retired executable syntax.

Rejection must be normal unsuccessful generator termination with a positive process exit code and a nonempty stderr diagnostic. Exact positive codes and diagnostic wording are unspecified. Successful generation followed by C compilation failure is insufficient. Crashes and nontermination are not acceptable rejection behavior. Do not reinterpret retired constructs as no-ops, integer operations, or empty-string matches.

String-valued marker state is no longer supported, including its participation in saved values, deferred-action snapshots, and persistence between parse calls. Integer versions of those facilities remain supported.

Method-shaped text in ordinary embedded C comments and C string literals is not executable marker syntax and must remain acceptable, including in unused rules. Reachable literals must retain that text at runtime. Existing intrinsic substitutions remain applicable, including ${prefix} within literals. No exact emitted comment formatting or retention of eliminated unused code is required.

## Features to Preserve

Preserve every unretired original assertion and the adjacent facilities described below. This retirement adds no expanded acceptance probes for unrelated original facilities or separate repairs of their reference limitations. Keep parser source/header generation and installed command discovery.

Keep %marker declarations and integer access as @name. Integer markers retain type ptrdiff_t, initial value zero, assignment, increment, decrement, arithmetic updates, signed arithmetic, and comparisons. Programmable predicates read and update live integer state and may control matching through @@. Preserve the supplied integer-marker assertions, explicit integer stack restoration, and the existing rollback behavior exercised after input advances; this string-marker retirement adds no separate automatic-rollback repair. Regular actions read the marker integers recorded when they were queued, not the final live values, and execute in match order. Marker access in actions remains read-only; the original error-action access boundary also remains intact.

Keep save() and restore() in programmable predicates for integer values. Nonempty nested saves restore in LIFO order, and each marker has an independent stack. This change adds no empty-stack behavior. Assigned integers persist across separate parse calls on the same context without reassignment. No additional separate-context guarantees are introduced.

Preserve captures, exact-text back-references, multiple and nested captures, numbering by opening-position order across a rule, capture positions, and $0 text through the current action position. Captures remain readable in predicates and error actions at their originally supported boundaries. Do not expand capture-lifetime or position-default guarantees.

Regular actions remain deferred until the top-level parse completes. Actions belonging to failed alternatives are discarded. Error actions run immediately when their associated element fails, can read earlier captures and partial-match text, and retain their ordering relative to deferred successful actions. Rule-variable bindings and $$ outputs remain usable.

Preserve ordinary PEG processing, including sequencing, ordered choice, character classes, supported escapes, grouping, quantifiers, non-consuming lookahead, beginning-of-input and end-of-input matching. Keep the supplied left-recursive arithmetic behavior, precedence, and left associativity.

Keep output naming, UTF-8 processing by default, byte-oriented processing with --ascii, and source mappings with --lines. Preserve source/header/common placement and early code placement before generated code and includes. Keep API prefix customization, user rules named start or context, and %value and %auxil customization.

Keep the supplied bundled ASCII, EOL-recognition, explicitly configured TAB, and AST examples. AST custom text is not marker string state. The AST preservation scope for this Flip is the scored original tree integration, child traversal, nullary and binary runtime cases, and unary-constructor compilation and the manager/node lifecycle calls present in the original fixture. Unary branches remain compilation prerequisites, but unary runtime behavior and custom-data-hook dispatch were not measured. No separate variadic-constructor availability certification is added. This scope clarification removes only construction-added behavioral certification; it changes neither the original task nor any original AST assertion, fixture, action, hook definition, or lifecycle call. Preserve the supplied -I import example and bundled imports through the installed default location. Keep intrinsic substitutions and agreement between the generator-version substitution and packcc --version.

Keep runtime debug hooks and their existing traversal order, without spurious or duplicate events. Undefined rule references must fail generation with a stderr diagnostic identifying the undefined reference.

## API Contract

The generator interface remains packcc [OPTIONS] [FILE]. Successful generation exits zero and emits the source/header pair. -o BASENAME selects BASENAME.c and BASENAME.h. Without -o, preserve the supplied input-stem output naming. After installation, packcc is discoverable on PATH; no particular executable installation filename beyond that discovery contract is required. The bundled import tree remains available at /usr/share/packcc/import without an extra -I flag or environment override.

With default types and prefix, generated parsers retain pcc_context_t *pcc_create(void *auxil), int pcc_parse(pcc_context_t *ctx, int *ret), and void pcc_destroy(pcc_context_t *ctx). The defaults are prefix pcc, value type int, and auxiliary type void *. The corresponding directives continue to customize these boundaries. Creation binds auxiliary data. Preserve callable destruction and every supplied lifecycle assertion. This retirement adds no separate universal allocation-release certification or allocator instrumentation requirement; the original task and its untested resource obligations remain unchanged.

Each parse call evaluates one match of the first grammar rule when input is available. A successfully processed call returns nonzero, including one that consumes the remaining input. A subsequent exhausted-input call returns zero before evaluating the start rule, firing actions, or producing debug events. The result pointer may be NULL when its value is not needed.

For programmable predicates, @@ is an int. Positive predicates initially receive one and proceed for any nonzero int, not only one; negative predicates initially receive zero and proceed when it is zero. Neither form consumes input itself. No private helper names, generated layouts, or particular deletion strategy are prescribed.