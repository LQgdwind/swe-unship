## Task Description

Update `Command` configuration loading to retire implicit RC discovery and built-in RC loading at the command configuration boundary. Automatic discovery must use JSON only. Applications that explicitly provide a custom parser must still be able to load explicitly selected `.rc` and `.toml` files.

Keep the existing configuration API, JSON behavior, command integration, and synchronous post-parse access intact. This is a focused removal of automatic and built-in RC support, not a redesign of configuration parsing or option handling.

## Requirement Changes

When `ConfigOptions.formats` is omitted, its default is now `[".json"]`. Search for `name.json` only; do not discover `.namerc`. This applies whether or not a custom parser is supplied and whether or not merging is enabled.

Ignored RC files must supply neither option values nor cached configuration values nor a configuration path. They must not shadow JSON in a later search directory or contribute keys to a merge. Do not invoke a custom parser for an RC file excluded by default discovery: its contents, including malformed text, must not cause a parsing error. On a fresh command with only ignored RC files available, parsing succeeds with ordinary option defaults unchanged, `getConfigValues()` returning an empty object, and `getConfigPath()` returning `undefined`.

An explicitly supplied `formats` array containing `".rc"` without a custom parser is an unsupported configuration request. Registration through `.config(...)` remains chainable, but `.parse(...)` must reject with an actual JavaScript `Error`. Validate this request independently of discovery: rejection is required even if no files exist, `searchPaths` is empty, another format has a matching file, or `".rc"` appears before or after another extension. Neither a new exception class nor an exact diagnostic message is required.

Supplying a custom parser permits explicitly requested `".rc"` files and retains the `.namerc` naming convention. This removal concerns `Command` configuration loading; standalone decoder helpers and their exports need neither be retained nor removed.

## Features to Preserve

Configuration remains opt-in. Nearby configuration files must not affect a command that has not enabled configuration, while configured commands use the current directory when `searchPaths` is omitted. Preserve JSON loading with both omitted formats and explicit `".json"` selection.

Preserve these discovery and merge semantics:

- Search directories in their supplied order, continuing past missing directories or directories without a matching configuration file. Within a directory, follow the requested format order for retained formats.
- `mergeConfigs` defaults to `false`. With merging omitted or explicitly disabled, use only the first matching file. Later-only keys must not enter either parsed options or cached configuration values.
- With merging enabled, combine the selected configurations from the search paths, retaining distinct keys and giving earlier paths precedence on conflicts. Cached values must reflect the combined configuration. The reported path must belong to an actual contributing file; no particular first-versus-last contributor preference is required for a multi-file merge.

Preserve precedence for the same option property: registered defaults are overridden by configuration, configuration by registered environment values, and environment values by CLI arguments. Do not change unrelated option-default evaluation.

Custom parsers must continue to support explicitly selected `".toml"` and `".rc"` formats. Deliver the actual file content string and apply recognized values from the returned plain object. Competing TOML and RC files must follow the supplied format order, including when that order is reversed, with the selected file determining the delivered content, applied values, and reported path. TOML retains `name.toml` naming. A content-only callback must remain a valid parser implementation; callers need not consume a path argument. Supplying a parser does not expand default discovery: omitted formats still discover JSON and pass its text to the parser, but do not discover TOML or RC files or invoke the parser for them.

Preserve JSON arrays for collect options, boolean `false`, numeric zero, negative numbers, and fractional numbers. Convert kebab-case configuration keys to camelCase in parsed options and cached getter values. Flatten nested configuration objects into dot-separated getter keys. Unknown configuration keys must not become parsed options; this does not require discarding them from cached configuration data.

Subcommands must continue to inherit parent configuration values. Child-specific configuration applies alongside inherited values, with child values winning conflicts. Standalone option actions must remain functional with configuration enabled.

Keep existing command and flag APIs unchanged outside this removal, including dispatch, arguments, options, environment registration, actions, help, completion, and error handling.

## API Contract

Retain `Command.config(options: ConfigOptions): this`, asynchronous `Command.parse(args?: string[])`, `Command.getConfigPath(): string | undefined`, and `Command.getConfigValues(): Record<string, unknown>`. Preserve the existing typed parse result, including `options`, `args`, executing `cmd`, and literal arguments.

The configuration parameter requires `name: string`. Its optional fields remain `searchPaths` and `formats` as arrays of strings, `mergeConfigs` as a boolean, and `parser` as a function accepting file content as a string and returning a plain object. Both a name-only configuration and a configuration supplying all optional fields must remain valid TypeScript inputs. This contract does not prescribe mutable versus readonly array declarations, a named type export, or a particular declaration or barrel layout.

Load configuration during parsing and cache it for synchronous getter access afterward. Cached scalar values, flattened nested values, and the selected path must remain available without rereading the file when that file is subsequently replaced or removed. No getter object-identity, mutability, copying, or reparse-invalidation guarantee is added. For a fresh command with no configuration found, getters return an empty object and `undefined`, respectively.

Malformed JSON must reject with the specific configuration-parse Error category (`ConfigParseError`); a nonnumeric string supplied through configuration to a number option must reject with the distinct configuration-validation Error category (`ConfigValidationError`). These must be actual JavaScript Errors in the corresponding distinct categories, not generic errors, non-Error lookalikes, or the opposite category. The category labels do not prescribe observable error-name strings, constructor-name strings, or constructor export locations. Keep configuration errors and types organized in the command configuration submodule, without requiring a particular module filename, barrel, or constructor export location. No exact error messages or broader validation rules are introduced.
