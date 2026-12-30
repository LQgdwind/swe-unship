## Task Description

Update `organize` to support the original standalone-action mode deferred from round one, while retiring inline Python filters from YAML configurations.

These are separate changes. Standalone mode lets a rule run supported actions once without scanning filesystem resources. Python-filter retirement makes configurations containing the removed predicate invalid at the public parsing boundary. Explicit Python actions remain supported, both for selected resources and in standalone rules.

Keep the existing rule pipeline and unrelated functionality intact. This is not a redesign of scanning, templates, action execution, or conflict handling.

## Requirement Changes

**Restore standalone actions.** Round one omitted the original ability to run actions without locations and filters. Implement that ability now:

- A rule without locations and filters runs its standalone-compatible actions exactly once, rather than scanning the current directory or running once per file.
- Support standalone `echo`, `shell`, `python`, and `write` actions using their existing configuration forms and options.
- Execute actions in declaration order and retain values published by earlier actions for subsequent actions in the same rule.
- A standalone Python action receives `path=None`. Its `print()` output goes through the configured output handler, and a returned dictionary becomes available to later templates under `python`, including nested values.
- Apply the existing tag-selection rules to standalone rules. Preserve the behavior of `tags`, `skip_tags`, and the special `always` and `never` tags.
- Standalone `write` must preserve append, prepend, overwrite, newline, encoding, parent-directory creation, and `clear_before_first_write` behavior. Simulation must not modify files or create directories, and a simulated write must not consume the first-real-write clearing state needed by a later real execution of the same configuration.

Do not replace or disable ordinary location-based execution when adding standalone dispatch.

**Retire inline Python filters.** `Config.from_string(yaml_string)` must reject scalar inline-code filter definitions whose YAML key is `python` or `not python`. Raise the existing public `ConfigError` during parsing, rather than returning a configuration that rejects the filter only when executed.

Validation applies throughout the configuration:

- Both positive and negated Python filters are invalid.
- They are invalid under `filter_mode: all`, `filter_mode: any`, and `filter_mode: none`. Combining a retired filter with an allowed filter does not make the rule valid.
- Execution-time tag selection cannot bypass parsing validation. A rule tagged `never` must still be rejected if it contains a retired filter.
- Validate later rules as well as earlier ones. An otherwise valid preceding rule does not permit a later Python-filter rule.

Do not silently ignore a retired filter, treat its code as an inert predicate, reinterpret it as an action, or return a configuration that retains its selection behavior. The configuration is invalid regardless of whether execution would reach that rule or filter.

The observable boundary is parse-time rejection, no configuration-induced effects from the rejected filter, and no use of that filter as a resource predicate or template-value producer. Rejection must not produce filter-driven filesystem changes, action output, or published values. This is not an additional restriction on effect-free private implementation steps.

The removal scope is limited to scalar inline-code filter entries submitted through `Config.from_string`. No new behavior is specified for other Python-filter configuration forms or direct filter-class construction. No particular error-message wording, new exception class, or internal registry arrangement is required.

## Features to Preserve

**Explicit Python actions.** Resource-based Python actions must retain access to the current resource through `path`, including reading its text. Their `print()` calls must route through the output handler. Returned dictionaries remain available under the `python` template variable to later actions, including downstream echo rendering and templated move destinations.

Python actions must also retain dictionary-style access to values published by preceding allowed filters. In particular, regex named captures remain accessible through the `regex` local, and computations returned by a Python action remain usable downstream. Removing Python filters must not remove this action input channel.

**Allowed filters and templates.** Non-Python filters retain their existing selection and value-publication semantics. Preserve `filter_mode` values `all`, `any`, and `none`, with `all` as the default: respectively, every filter must pass, at least one must pass, or none may pass. Allowed filters still support negation by prefixing the filter's own YAML key with `not `, including the single separating space.

Positive and negated extension filters must continue to combine correctly under `any`, accepting resources that pass either branch and excluding resources that pass neither. Extension matching remains case-insensitive and accepts lists.

Preserve the existing template engine, including single-brace Jinja expressions, attribute access, slicing, method calls, and accumulated variables. This task does not restrict Python expressions supported by templates.

**Sequential action chains.** Regex captures remain available to rename templates. Rename updates the current resource path, subsequent copy operates on the renamed resource, and downstream echo sees the current filename. Copying into a slash-terminated destination preserves the filename and contents while leaving the renamed source in place. Preserve copy's `continue_with` choices, `copy` and `original`, with `copy` as the default.

**Remaining original functionality.** Apart from the explicitly retired Python-filter capability, retain the original packaging, configuration, scanning, filtering, action, and conflict-resolution requirements. In particular, preserve:

- YAML anchors and configuration validation.
- Multiple locations, recursive traversal, exclusions, and file and directory targets.
- Natural-sort traversal and its observable effects on duplicate selection, conflict naming, and write order.
- Sequential multi-rule workflows and current-resource path propagation.
- Existing copy, move, rename, delete, write, shell, tag-selection, conflict-resolution, and simulation behavior.

Keep the setuptools-based package editable-installable with its dependencies declared. The environment is offline and dependencies are already installed; do not download or install packages or add dependencies outside the originally supplied runtime libraries.

## API Contract

The public imports remain `Config` and `ConfigError` from `organize`, and `SavingOutput` from `organize.output`.

`Config.from_string(yaml_string)` returns a `Config` for valid configurations and raises `ConfigError` for invalid configuration structure. Scoped `python` and `not python` filter entries now belong to the invalid category. Their rejection must be observable from the parsing call alone, without calling `execute`. Valid standalone rules without locations and filters must be accepted.

Retain the existing execution interface, including `Config.execute(simulate=True, output=Default(), tags=set(), skip_tags=set())` and existing additional parameters. With `simulate=False`, execution performs the retained actions. Simulation preserves its existing non-modifying filesystem behavior, including for standalone writes. No new execution return-value contract is introduced.

`SavingOutput.messages` remains the list of message strings emitted during execution, including Python-action prints and downstream echo messages. Preserve action ordering and existing resource-enumeration order. Standalone execution is a single ordered action dispatch without filesystem-resource enumeration.

Python-filter rejection must not reject `python` entries in an actions list, disable allowed negated filters, or remove supported template expressions. Internal registries, helper functions, and direct filter-class APIs are not prescribed by this contract.
