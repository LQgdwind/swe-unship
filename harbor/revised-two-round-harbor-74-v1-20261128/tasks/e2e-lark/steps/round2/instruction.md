## Task Description

Implement the source-reconstruction capability deferred from the existing Lark implementation, and migrate the public parser constructor to a deterministic-parser edition: retire explicit Earley construction and make LALR the default.

This is not a redesign of grammar compilation, contextual lexing, tree shaping, or transformation. Preserve supported LALR workflows, including ordinary and interactive parsing, serialization, indentation handling, and tree processing. Keep the package importable as `lark`, pure Python, and free of runtime dependencies. The environment is offline; do not install packages.

## Requirement Changes

Restore `lark.reconstruct.Reconstructor(parser)` with `reconstruct(tree) -> str`. For a supported parser configured with `maybe_placeholders=False`, reconstruct source from its parse tree, reinserting discarded grammar literals while preserving terminal values and grammatical order. Support aliases, inlined rules, optional branches, and repetition. Reconstruction must use the supplied tree, including changed terminal children, rather than return cached input text.

Reconstructed source must reparse to an equal tree within this lexical-separation boundary:

- Retained terminal values and reinserted literals must provide sufficient separation, or needed separation between identifier-continuation characters must be achievable with a single ASCII space accepted by an ignored terminal.
- Automatic spacing is limited to those character boundaries and that ignored space. Do not add spaces to whitespace-significant grammars.
- Grammars requiring a tab, newline, or another separator not satisfied by this rule are outside the reparse-equivalence guarantee, even if their original input parses successfully.
- Discarded regular-expression terminal values are not synthesized without caller-provided substitutions. Original ignored whitespace need not be reproduced, and no additional formatting convention is required.

Retire `Lark(grammar, parser='earley', **options)`. Otherwise valid Earley construction requests must raise the existing public `lark.exceptions.LarkError`, or a subclass, during construction and before any parse call. No parser is returned. The message must contain both `Earley` and `lalr`, identifying the retired backend and migration target; callers must not need a new exception import.

This retirement applies across grammars using ambiguity handling, overlapping terminals, recursive aliases, optional children, ignored whitespace, or productions whose input could later be incomplete. Earley parsing and ambiguity-preserving output through this constructor are no longer supported.

Omitting `parser` must select LALR. Consequently, omitted-parser construction with `ambiguity='explicit'` must raise public `LarkError` during construction; no exact message is required. The default must support deterministic grammars with repeated items and ignored whitespace through both ordinary and interactive parsing. Interactive iteration exposes consumed named terminal tokens, and completing the session with EOF produces a `Tree` equal to the ordinary result, using the configured start-rule name.

Explicit `parser='lalr'` remains supported. This change adds no requirements for other parser names, unsupported lexer configurations, reflection signatures, or private backend representations. Earley internals may remain for internal tree matching; their modules, imports, and deletion strategy are not contractual.

## Features to Preserve

Preserve existing LALR grammar compilation and tree building:

- Contextual lexing selects the terminal accepted at the current grammatical position when equal-length, equal-priority regex terminals overlap, including identical definitions used in different positions. Reserved literal keywords retain precedence over a general identifier terminal. Children retain grammatical order, token types, and values.
- EBNF alternatives, repetition, grouping, postfix optionals, built-in terminal imports, terminal priorities, and declared postlex terminals remain usable. Inline string punctuation and underscore-prefixed terminals remain filtered from ordinary tree children.
- Aliased alternatives always produce their named `Tree`, including single-child alternatives of `?` rules. Unaliased single-child `?` alternatives still inline. Arithmetic trees preserve grammar-defined precedence, left associativity, and nested-parenthesis behavior.
- `maybe_placeholders=True`, including its existing default, inserts `None` for an absent bracket optional. With `False`, it contributes no child. An absent postfix `?` never contributes a placeholder. Present optional terminals retain their types, values, and order, including after an absent bracket optional.
- Tokens retain correct one-indexed starting line and column across ignored multiline whitespace. Their `end_line` and `end_column` remain positive integers for these workflows; no additional endpoint convention or position attribute is imposed.

Preserve bottom-up `Transformer` dispatch with child lists, alias-based dispatch, scalar and collection results, removal through `Discard`, side-effect traversal with `Visitor`, and positional child arguments through `v_args(inline=True)`. Arithmetic evaluation and nested JSON-like object and array transformations must continue to support numeric, string, Boolean, and null values.

Preserve `Tree` lookup, predicate search, bottom-up subtree iteration, readable `pretty()` output, structural equality, and consistent hashing for equal trees. Preserve `Indenter` integration with declared indentation tokens for blocks and nested blocks, LALR serialization round trips, and independent interactive-state copying. Reconstruction must retain essential content and satisfy the reparse guarantee described above. These requirements introduce no additional serialization formats or input types.

## API Contract

The public calling convention is `Lark(grammar, parser='lalr', start='start', **options)`. Preserve the existing grammar-input boundary. Ordinary tree-building calls to `parse(text, on_error=None)` return a `Tree`; preserve the documented post-parse `Transformer.transform(tree)` workflow and its results.

`parse_interactive(text)` remains available for LALR, including omitted-parser construction. `iter_parse()` yields consumed tokens, and `feed_eof(last_token=None)` completes parsing and returns the tree. An independent `copy()` permits equivalent completion without changing the original session's result.

`save(f)` and `Lark.load(f)` retain the file-object, pickle-based LALR serialization boundary. `Reconstructor(parser).reconstruct(tree)` returns a string for parsers configured with `maybe_placeholders=False`.

Preserve the public exception hierarchy under `LarkError`:

- Invalid grammar syntax raises `GrammarError`, including when `parser` is omitted.
- Incomplete supported LALR input raises `UnexpectedToken` or `UnexpectedEOF` after successful construction.
- Invalid tokens or unmatched characters may raise `UnexpectedToken` or `UnexpectedCharacters` at the lexer/parser boundary.
- `UnexpectedToken` retains its documented token, expected-terminal information, line, and column. `UnexpectedCharacters` retains its documented starting line and column.

Preserve LALR `on_error` behavior. Parser-level unexpected tokens reach the callback with their documented token and diagnostic attributes. Returning true requests recovery; returning false declines recovery and propagates the error. A contextual lexer may instead reject an invalid token as `UnexpectedCharacters` before callback delivery. No additional recovery behavior, exact diagnostic wording, or end-marker spelling is required.
