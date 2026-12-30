## Task Description

Retire pyupgrade’s documented migration of the `six` compatibility shims listed below. Projects may intentionally retain compatibility code; automatically replacing this finite set of shims is no longer part of the tool’s modernization policy.

Make this change through the existing `python -m pyupgrade` command-line interface. Retired constructs must become non-candidates, not invalid input. Continue modernizing native Python syntax and unrelated compatibility imports. Do not introduce a replacement API or an option that restores the retired rewrites.

Keep edits minimal: preserve formatting, spacing, comments, and unrelated source outside supported rewrite locations. A file containing only retired candidates must remain byte-for-byte unchanged. Their presence must not prevent an independent supported rewrite elsewhere in the same file.

## Requirement Changes

Stop treating the following documented constructs as rewrite candidates:

- The `six.text_type` attribute, and `six.string_types` used as the type argument of an `isinstance` predicate. The latter requirement is limited to this predicate context; it does not establish new obligations for other uses of `string_types`.
- Calls to `six.u`, `six.b`, `six.int2byte`, and `six.callable`. Preserve the wrappers or qualified calls rather than replacing or eliminating them.
- The `six.Iterator` class base. Preserve the base and its surrounding class syntax.
- The `six.with_metaclass` pseudo-base and the `six.add_metaclass` class decorator. Do not translate either into a native metaclass declaration.
- The `six.python_2_unicode_compatible` class decorator. Do not delete it.
- Calls to the mapping helpers `six.iteritems`, `six.iterkeys`, `six.itervalues`, `six.viewitems`, `six.viewkeys`, and `six.viewvalues`. Do not replace them with native mapping methods, including when used in loop expressions.
- Statement-level calls to `six.raise_from`. Do not convert them into exception-chaining statements.
- Qualified `six.moves` attributes for `filter`, `input`, `map`, `range`, and `zip`. Preserve these qualified value expressions, including calls through `six.moves.range`.
- Imports of those same five builtin names using `from six.moves import ...`. Do not delete these imports merely because the imported name is a Python 3 builtin.

This is a finite retirement, not a new specification for every `six` API present in the repository. Additional `six` APIs and unsupported source shapes are outside the added contract.

Apply the retirement under the default Python 3 target without requiring a special flag. In mixed files, retain the retired syntax while applying independent native rewrites. In particular, native set-constructor modernization must remain effective beside a retained `six.text_type` expression, and that native edit must still count as a changed file.

## Features to Preserve

Preserve the existing non-retired modernization behavior and its target-version boundaries. Do not disable shared processing merely because it also supported a retired transformation.

- Keep native string normalization, including redundant native `str` calls and empty construction, and conversion of primitive-literal `type` calls to builtin type names. Keep Unicode-prefix removal, invalid-escape repair, and supported literal encoding-to-bytes transformations.
- Keep set and dictionary literal/comprehension rewrites, including singleton sets, generator forms, and conditional comprehensions. Empty set construction must remain a set rather than becoming an empty dictionary.
- Keep native object-base removal and explicit class/self `super` simplification. Keep redundant parentheses removal for the supported single-argument `print` form and unittest method-alias modernization, including `assertEquals` to `assertEqual`.
- Keep literal identity-comparison normalization, duplicate-type and duplicate-exception folding, redundant `open` mode normalization, `OSError` alias modernization, redundant encoding-comment and future-import removal, re-yielding-loop conversion, trivial `defaultdict` factory simplification, and unpacked-list-comprehension conversion.
- Keep sequential format-field auto-numbering and positional or mapping percent-format conversion, carrying supported precision specifications into format fields. `--keep-percent-format` must continue to suppress percent-format conversion.
- Keep unrelated import modernization. Collections `Mapping` imports must still migrate to `collections.abc` under `--py36-plus`. Mock imports migrate to `unittest.mock` by default; `--keep-mock` preserves them.
- Under `--py36-plus`, retain supported positional and named f-string conversions, including attribute fields, conversions, format specifications, and multiple named fields. Retain `NamedTuple` and `TypedDict` call-to-class conversion, verbatim field annotations, directly imported `NamedTuple` recognition, and preservation of `total=False`. Keep `typing.Text` modernization.
- Keep target-based `sys.version_info` branch simplification for supported tuple, major-index, and major-attribute comparisons. Preserve the selected branch and dedent it; remove untaken guards without an alternative; retain the existing collapse of supported alternative chains. Higher targets must continue to adjust the applicable version boundary.
- Retain `subprocess.run` keyword modernization under `--py37-plus`, empty `lru_cache` decorator-parenthesis removal under `--py38-plus`, unbounded-cache modernization under `--py39-plus`, and the UTC alias modernization under `--py311-plus`.
- Retain existing PEP 585 generic modernization under `--py39-plus` and PEP 604 optional/union modernization under `--py310-plus`, including nested generic conversion. Preserve their existing annotation/runtime-typing eligibility and import-retention boundaries.

Independent retained transformations must continue to compose within one invocation, rather than requiring separate runs for each feature. These preservation requirements retain existing supported forms; they do not expand recognition to arbitrary expressions or class shapes.

## API Contract

The public invocation remains `python -m pyupgrade [OPTIONS] <file> [<file> ...]`. Process source files and rewrite them in place; the input programs are not executed and do not need to import or run `six` for the retirement to apply.

The default target remains syntax safe for Python 3. Preserve existing target options from `--py36-plus` through `--py314-plus`, with higher targets implying lower-target capabilities, subject to the finite retirement above. Keep existing option semantics, including `--keep-mock`, `--keep-percent-format`, and `--keep-runtime-typing`.

For successful processing, return integer process status `0` when no file changes and `1` when any file changes. With `--exit-zero-even-if-changed`, still perform supported edits but return `0`.

Consequently, an otherwise unchanged file containing only listed retired syntax returns `0` with identical contents. A mixed file changed by a retained rewrite returns `1` unless the exit-zero option is supplied. Retired syntax must not trigger rejection or a production exception. No additional error behavior or internal Python API is introduced by this change.
