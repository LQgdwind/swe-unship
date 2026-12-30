## Task Description
Update the existing pure-Python `yaml` parser and emitter in the second round of a two-round task. Restore loading of the original `!!omap` and `!!pairs` collection types, which was deferred from round one, and retire string-valued literal and folded block scalars from the safe-loading APIs.

These changes are separate: ordered-collection loading is added, while block-string loading is removed. Configuration consumers should use quoted multiline strings instead of literal/folded block strings and their trailing-newline controls. Preserve the rest of the existing parser and emitter behavior.

The environment is offline. Use only the Python standard library; do not install dependencies or add installation steps. The project is installed by the supplied offline setup using `pip install -e . --no-build-isolation`.

## Requirement Changes
- **Round-one boundary:** Round one implements the original parser/emitter requirements except loading `!!omap` and `!!pairs`. Those constructors and their registrations are absent from the round-one implementation. Ordinary mappings, sequences, scalar resolution, aliases, streams, binary values and sets remain available, as does string-valued block-scalar loading. No special error behavior for the deferred tags is required in round one.
- **Restore ordered-collection loading in round two:** Both `yaml.safe_load` and `yaml.safe_load_all` must support the standard YAML 1.1 source forms of `!!omap` and `!!pairs`: block or flow sequences of singleton mappings, either at the root or nested. Return a Python list of tuples in source order. Preserve repeated keys in `!!pairs`; an empty tagged sequence produces an empty list. Construct children using the retained scalar and collection rules. Support aliases with object identity preserved and ordered collections in multi-document streams. This does not introduce a requirement to emit these tags.
- **Retire block strings in round two:** Through `yaml.safe_load` and consumption of `yaml.safe_load_all`, reject string-valued block scalars using any of `|`, `|-`, `|+`, `>`, `>-` or `>+`. This applies both to implicitly string-valued scalars and to scalars explicitly tagged `!!str`. Raise `yaml.YAMLError` or a subclass rather than returning the block string.
- **Keep the deletion boundary narrow:** This is a string-loading restriction, not a general prohibition on block syntax. Tagged `!!binary` blocks remain supported. The same distinction applies inside restored `!!omap` and `!!pairs` collections: binary blocks and quoted strings remain valid children, while implicit or explicit `!!str` block strings are rejected.
- Keep both safe-loading functions available. No particular exception message, new exception class, private implementation structure, registration mechanism, private-call restriction or earlier rejection timing is required. This change establishes no additional behavior for other loading APIs.

## Features to Preserve
Except for the block-string retirement and restoration of the deferred collection types, retain the original task's behavior.

**Loading and scalar resolution**

- Preserve block and flow mappings and sequences, nested collections, ordinary scalar loading and multi-document streams. Return `dict` for mappings, `list` for sequences, the appropriate Python scalar types, `bytes` for `!!binary`, and `set` for `!!set`. Collection tags retain their standard YAML 1.1 source forms.
- Preserve the existing YAML 1.1 resolver with its specified deviations. Only `true`/`True`/`TRUE`, `false`/`False`/`FALSE`, `yes`/`Yes`/`YES`, `no`/`No`/`NO`, `on`/`On`/`ON` and `off`/`Off`/`OFF` implicitly resolve to booleans. Single-letter `y`/`Y`/`n`/`N` remain strings.
- Integers support decimal, `0b` binary, `0x` hexadecimal, leading-zero octal and base-60 forms, including their optional leading signs and supported underscore separators. A leading-zero digit run is octal only if every digit is between 0 and 7; a run containing 8 or 9 remains a string. Python-style `0o` notation remains a string.
- Float exponents require an explicit sign; an exponent without one remains a string. Leading-dot mantissas and the supported infinity/NaN spellings remain floats. Colon-separated base-60 values resolve to integers or floats according to whether the last group has a fraction; a first group starting with zero leaves the value a string.
- Preserve null resolution for `null`/`Null`/`NULL`, `~` and empty values. Date-only timestamps produce `datetime.date`; timestamps with a time part produce `datetime.datetime`, including supported timezone forms.
- Quoting prevents implicit type resolution. Quoted strings, including double-quoted newline escapes and supported escape sequences, remain valid alternatives to block strings.
- Explicit `!!str`, `!!int`, `!!float`, `!!bool` and `!!null` tags continue to select their constructors, subject to the new `!!str` block restriction. Explicit booleans accept only the listed boolean spellings; unsupported spellings are errors. Explicit null maps any content to `None`.

**Aliases, streams and errors**

- Preserve anchors, aliases and `<<` merging of one or more mapping aliases. Aliases may reference an enclosing node still being constructed, including recursive structures, and must preserve object identity.
- Undefined aliases and duplicate anchor definitions remain errors. Invalid YAML raises a `yaml.YAMLError` subclass, including bad indentation, unclosed quotes and tabs used as structural whitespace in indentation or flow-collection separators.
- Empty, whitespace-only and comment-only input loads to `None`. Multi-document loading continues to yield separate document objects.

**Dumping**

- Preserve the existing dumping APIs, options, formatting and round trips. Do not change dumping behavior merely to implement the loading restriction.
- Block style remains the default. Mapping values use the configured indentation, defaulting to two spaces. Block-sequence markers align with their parent key; mapping entries within sequence items continue beneath their first entry.
- Preserve lowercase boolean/null output, existing float formatting, and date/datetime formatting. Datetimes use a space between date and time, include microseconds when present, and append timezone offsets directly as signed `HH:MM`; dates use `YYYY-MM-DD`.
- Strings that would otherwise resolve to another type or be ambiguous YAML remain single-quoted, while unambiguous strings remain plain. Strings whose only special characters are newlines remain single-quoted, using folded blank and continuation lines, and reload to the original string. Non-foldable control characters such as tab, NUL and carriage return force double-quoted escaped output.
- Non-ASCII characters remain escaped in double-quoted scalars when `allow_unicode` is falsy and are emitted literally when it is true.
- Preserve document markers: plain scalar roots receive a `...` end marker; mappings and sequences do not receive one by default. Preserve key sorting, explicit start/end markers, flow-style output, indentation and preferred-width wrapping.
- Continue emitting `bytes` with `!!binary` and sets with `!!set`. Unsupported objects raise a `yaml.YAMLError` subclass.

## API Contract
The package remains importable as `yaml`, with `yaml.YAMLError` as its base exception class.

- `yaml.safe_load(stream)` parses a YAML string or stream and returns the constructed Python object. It now supports the deferred ordered-collection tags and raises `yaml.YAMLError` or a subclass for the retired string-valued block forms.
- `yaml.safe_load_all(stream)` yields one constructed Python object per document. Consume the iterator to perform loading and observe errors; a retired block string must raise when its document is consumed. Merely obtaining the iterator need not raise.
- For either loader, `!!omap` and `!!pairs` produce lists whose entries are tuples, preserving source order. `!!pairs` retains duplicate keys. Empty tagged sequences produce empty lists. Nested values, aliases and multi-document use obey the preserved loading rules and the same string/binary boundary.
- `yaml.safe_dump(data, stream=None, default_flow_style=False, sort_keys=True, indent=None, width=None, allow_unicode=None, explicit_start=None, explicit_end=None, default_style=None)` retains its existing serialization behavior and returns a string when `stream` is `None`.
- `yaml.safe_dump_all(documents, stream=None, **kwds)` retains multi-document serialization and its existing keyword options.

No particular error text or internal design is required for the changed loading behavior. The required observable distinction is that retired string blocks fail, while quoted strings, tagged binary blocks and the restored ordered collections continue to load under their specified contracts.
