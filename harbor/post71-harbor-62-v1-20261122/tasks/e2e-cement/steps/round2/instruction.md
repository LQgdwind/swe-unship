## Task Description

Retire implicit environment-variable value overrides from Cement’s default configuration backend, selected with `config_handler="configparser"`. Reads must reflect explicitly supplied configuration defaults, parsed files, and runtime writes rather than ambient process environment. Applications needing environment integration can perform it explicitly before supplying configuration.

Keep the public configuration APIs functional. Removing substitution must not reject supported configuration names, turn valid reads into exceptions, or delete or modify conflicting environment variables. The stored-value behavior must also apply to configuration read by a dispatched controller and included in JSON output.

## Requirement Changes

For existing stored section/key pairs, `get(section, key)`, `get_section_dict(section)`, and `get_dict()` must report current stored values despite formerly recognized conflicting environment variables. This applies to the application's own section and other sections, including supported punctuated names.

Introducing or changing a conflicting variable after setup must not change read results. Repeated runtime `set()` operations must immediately affect direct reads and both exports without disturbing other entries. Explicit file parsing must update storage despite conflicts. Later files replace supplied entries while preserving entries they omit. A subsequent runtime write supersedes a parsed value.

Conflicting environment variables retain their assigned values throughout reads, exports, parsing, updates, and controller execution. Stored-value authority must not be a setup-time snapshot.

## Features to Preserve

Preserve application-section creation, context-manager lifecycle behavior, section discovery, ordinary storage, and dictionary exports. Preserve originally supported non-string configuration values used by framework handlers; do not introduce blanket string conversion during storage, reads, or exports.

Preserve `merge(dict_obj, override=True)`: the default and explicit `True` replace supplied existing entries while retaining omitted entries. With `override=False`, existing entries survive and missing entries are added. Preserve explicit file parsing and ordered precedence.

Preserve controller dispatch, argument parsing, JSON rendering, `app.extend()`, and lifecycle hooks. Rendered JSON preserves the command's input fields and values. `pre_run` occurs before command execution and `post_run` afterward; a snapshot taken by the command before rendering contains the pre-run event but not the post-run event.

All genuine original obligations outside the retired configuration-source behavior remain binding, including adjacent configuration backends, output handlers, hooks, handlers, extensions, utilities, mail, and public compatibility imports.

## API Contract

The default backend remains `"configparser"`. Its `get()`, `get_section_dict()`, and `get_dict()` return current stored values without implicit environment substitution. Supported `set()` and `parse_file()` updates remain observable. Automatically created configuration sections remain permitted. This change adds no `parse_file()` return-value constraint.

This Flip certifies retirement of implicit environment substitution for `config_handler="configparser"`. It adds no preservation requirement for previously untested JSON/YAML configuration environment overrides. The inherited configuration methods may change along with the default backend; no unchanged JSON/YAML environment behavior is certified. All original JSON/YAML parsing, parsed-value precedence, output, and framework obligations remain binding. Unrelated framework environment controls retain their genuine original obligations. No private helper, internal import alias, storage representation, annotation, or reflection signature is required.

No new behavior is specified for missing configuration names, malformed inputs, missing files, or extra backend keywords. Preserve genuine original boundaries without expanding this task's scope.