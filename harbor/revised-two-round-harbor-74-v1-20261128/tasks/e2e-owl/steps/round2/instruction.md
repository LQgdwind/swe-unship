## Task Description

Complete Owl’s generated reference-equality API while narrowing its user-facing grammar DSL to explicitly structured patterns. Owl remains a C command-line parser generator: it interprets grammars directly or emits self-contained C parser headers. Applications should express expression structure using ordinary rules, named choices, repetition, and guard brackets rather than automatic operator recognition and operator-tree construction.

Generated reference equality was deferred from the first implementation and must now be added. Independently, retire user-defined operator groups at the public grammar boundary. This retirement does not remove compilation mode, named choices, recursive parsing through guards, reference traversal, or internal machinery needed to operate Owl.

## Requirement Changes

Reject active `.operators` declarations for all six families: `prefix`, `postfix`, `infix left`, `infix right`, `infix flat`, and `infix nonassoc`. This includes grammars containing multiple groups and otherwise valid, explicitly versioned `owl.v4` grammars. Apply the same boundary to file-based and inline grammars in interpreter and compilation modes.

Rejection must exit nonzero and write a nonempty diagnostic to stderr. No particular wording or nonzero status is required. Do not silently ignore a group, reinterpret its associativity, or accept it with partial operator behavior. Rejected invocations must emit neither a parse tree nor a generated header.

Enforce these observable rejection boundaries:

- Reject before opening or consuming interpreter input, whether supplied through stdin or `-i`. An input file or named pipe must not delay rejection of the grammar.
- On compilation rejection, leave an absent requested output path absent. If the output file already exists, preserve its contents byte-for-byte without truncating, replacing, or modifying it.
- When compilation output would go to stdout, rejection must leave stdout empty.

These are public rejection and side-effect requirements, not restrictions on effect-free private computation. Operator-like text used as ordinary quoted tokens or comments is not itself an active operator-group declaration.

Add the deferred generated function `bool owl_refs_equal(struct owl_ref a, struct owl_ref b);`, including a usable declaration and implementation. It compares matched-node identity, not token text or structural similarity. References to the same node compare true; distinct nodes compare false. The result must be symmetric, including comparisons between siblings and between a root and a child. Corresponding nodes belonging to distinct simultaneously live trees compare false even when the trees were parsed from identical input. Apply the existing custom-prefix mechanism to this API as well.

## Features to Preserve

Keep existing behavior for retained grammars and generated parsers. In particular:

- Named choices must retain interpreter labels, generated choice enums, typed getters, and token payload access. Removing operator groups must not remove ordinary alternatives or named choices.
- Guard brackets must continue to support recursive rules, including nested structures. Preserve interpreter rule labels and generated typed traversal into nested rules.
- Repetition and list behavior must remain intact: ordered traversal with `owl_next`, exact counts, bounded ranges with both limits enforced, and delimiter-separated repetition. Inputs violating retained bounds or delimiter requirements must still fail.
- Reference-level choice exclusion and `@name` field renaming must retain their meanings. Excluded alternatives remain unavailable at that reference, and separately named occurrences remain distinct generated fields in source order.
- Generated parsers must retain construction from strings and `FILE *`, options-based construction, tree destruction, and error retrieval. Empty options with neither an input string nor file produce an error tree reporting `ERROR_INVALID_OPTIONS`. Invalid-token errors retain localized, nonempty source ranges; truncated input retains `ERROR_MORE_INPUT_NEEDED`.
- Custom-token callbacks must retain their public callback signature, token-type constants, `tokenize` and `tokenize_info` options, payload storage, and typed payload retrieval. Preserve normal whitespace handling between callback-produced tokens. No new defaults for uninitialized options are required.
- Custom generated-name prefixes must continue to produce compilable headers with consistently renamed public names and implementation macros.
- Repeated interpreter runs on identical retained inputs must remain deterministic, and repeated compilation of identical retained grammars must produce byte-identical headers.

Keep the existing build, CLI, tokenization, version handling, diagnostics, and other behavior outside these changes. Retained parser functionality must remain usable rather than being disabled as a shortcut to rejecting operator groups.

## API Contract

The default build must still produce `./owl`. Preserve grammar-file invocation and inline grammar input through `-g`, interpretation from stdin or `-i`, compilation through `-c`, output selection through `-o`, and generated-name prefix selection through `-p`. Successful retained invocations continue to exit zero. Operator-group rejection is reported by the Owl invocation itself; it must not require compiling or running a generated artifact to discover the failure.

Generated headers remain self-contained C interfaces. Defining `OWL_PARSER_IMPLEMENTATION` before inclusion provides their implementation. Preserve `struct owl_tree`, `struct owl_ref`, typed `parsed_<rule>` interfaces, root getters, token getters, `owl_next`, `owl_tree_get_error`, and the existing construction and destruction functions. Ordinary named choices, guard recursion, repetition, `rule\:choice` exclusions, and `rule@name` field names retain their public semantics without operator groups.

The new equality function accepts valid references obtained through retained root, typed-getter, and traversal APIs on live, successfully parsed trees. It returns a Boolean indicating whether both references identify the same matched node. Reobtaining a reference to that node must not change the result; traversing to another matched node must make the comparison false. Tree identity is part of node identity, so corresponding roots or children from distinct live trees compare false in either argument order. Do not substitute payload equality or structural equality. No new behavior is specified for null, exhausted, or destroyed references.

With `-p <prefix>`, the equality function, reference type, related public interfaces, and implementation macro must follow the existing naming substitutions. A consumer using the renamed interface must be able to compile, link, and perform the same identity comparisons. Declaration whitespace and source formatting are not part of the API contract.
