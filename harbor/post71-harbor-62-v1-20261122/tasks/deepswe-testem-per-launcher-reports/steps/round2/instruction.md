## Task Description

Retire clock-derived report destinations in Testem while preserving per-launcher reporting. CI artifact collectors need stable destinations; run timestamps can be attached externally as artifact metadata rather than incorporated into paths by Testem.

Report destinations containing the exact tokens `<date>` or `<timestamp>` must no longer be accepted for execution. Apply this policy consistently to configuration validation, configured path expansion, standalone path expansion, direct report-file construction, and Reporter construction. Keep these public APIs available. This change must not restore aggregate-only reporting: destinations using only `<launcher>` must continue to produce separate launcher files alongside combined stdout output.

The relevant production boundaries are in `lib/config.js`, `lib/utils/report-file.js`, and `lib/utils/reporter.js`. Launcher sanitization and optional TAP summaries and XUnit metadata remain outside the removal.

## Requirement Changes

Reject any destination string containing an exact occurrence of `<date>` or `<timestamp>`. The policy applies to either token alone, nested destinations, repeated occurrences, mixtures of the temporal tokens, and composition with `<launcher>`, regardless of token position.

- `Config.validateReportFile()` must handle these configured string destinations without throwing. Return `valid: false`, a nonempty `errors` array, and a `warnings` array.
- `Config.getExpandedReportFile(launcherName?)` must throw an `Error` for a configured temporal destination. It must not return either an expanded path or a path containing the retired token literally.
- `ReportFile.expandPath(templatePath, options)` must throw an `Error` for a temporal destination. An empty options object, an explicitly supplied `date`, or a supplied `launcher` must not make that destination executable.
- `new ReportFile(reportFile, options)` must throw an `Error` before creating parent directories or opening the destination file. This includes temporal destinations supplied with explicit empty options or date/launcher fields.
- `new Reporter(app, stdout, path)` must reject temporal destinations immediately during construction, whether the destination is aggregate or includes `<launcher>`. Rejection must precede directory creation, file opening, and any writes to the supplied stdout stream. This ordering also applies when the selected reporter normally writes during initialization, including `dot`, as well as `xunit`.

Reporter must not defer rejection until `onStart()` or `report()`. No execution boundary may leave retired tokens literal, discard their path components, select a replacement destination, or fall back to aggregate output. No particular error message or new exception class is required.

The retirement concerns destination validation and execution, not lexical detection. Temporal tokens must remain recognizable by the existing detection APIs. Do not introduce replacement syntax, escaping rules, or case-insensitive aliases. Validation of unknown variables does not establish permission to execute them.

## Features to Preserve

Launcher-only destinations must retain partitioning for XUnit, TAP, dot, and TeamCity reporters. Each file must contain only its launcher's results and corresponding output: XUnit counts and failures, TAP plans, dot output, and TeamCity messages must remain launcher-local. Multiple pages reported under the same launcher name must aggregate into that launcher's file. Nested parent directories must still be created for supported destinations.

Keep combined results on stdout while files are partitioned. The internal `testem` launcher must not create a launcher file. Repeated `finish()` calls must not duplicate finalized output or corrupt XML. `close()` must finalize reporting and resolve only after all launcher files have completed writing; completed XUnit files and combined XUnit stdout must remain well-formed XML. Global pass/fail accounting, including `hasPassed()`, must continue to reflect results across launchers.

Ordinary literal destinations without template variables must continue to support a single aggregate report containing all launcher results. With an explicit options object, standalone literal-path expansion must leave the path unchanged. Direct ReportFile construction must support nested literal paths, expose the destination through `getFilePath()`, accept writes through `outputStream`, and make completed contents readable after `close()` resolves.

Preserve filesystem-safe launcher substitution through Config, ReportFile, and Reporter. Each slash, backslash, colon, asterisk, question mark, double quote, angle bracket, vertical bar, or parenthesis becomes one underscore; each consecutive whitespace run becomes one underscore. Keep `Launcher.getSanitizedName()`, `Launcher.sanitizeLauncherName(name)`, and `ReportFile.sanitizeLauncherName(name)`. Launcher static sanitization returns `unknown` for null or undefined input.

Keep optional TAP per-launcher summaries and XUnit launcher properties. When TAP launcher summaries are not enabled, omit them; enabling `tap_show_launcher_summary` adds the `Per-launcher summary` with comma-separated total, pass, fail, and skip counts for each launcher. Preserve alphabetical launcher ordering and the existing `N tests, N pass, N fail, N skip` format. Disabling it omits that summary.

Preserve `XUnitReporter.getLauncherStats()` and `setLauncherName(name)`. With `xunit_include_launcher_properties` explicitly enabled, metadata includes `launchers` and `${launcher}_pass`/`${launcher}_fail` properties. With that option enabled and a launcher explicitly designated by `setLauncherName(name)`, include the `launcher` property. With the option explicitly disabled and no designated launcher, omit the properties element. No metadata default for an omitted option, precedence between disabling and designation, or automatic launcher designation in partitioned reports is prescribed. Existing report-body metadata, including timestamps, is not removed by this destination-policy change.

## API Contract

Keep the existing Config, ReportFile, and Reporter entry points and argument conventions. Config continues to read `report_file` through its existing configuration API. Unset `report_file` remains valid, and `Config.getExpandedReportFile()` returns `null` when it is unset. Launcher-only validation remains successful. Unknown template variables remain validation errors with nonempty diagnostics identifying them as unknown. A launcher template without a recognized report extension continues to produce a warning; recognized extensions are `.xml`, `.tap`, `.txt`, and `.json`, case-insensitively.

Preserve Config's boolean `hasLauncherTemplate()`, `hasDateTemplate()`, `hasTimestampTemplate()`, and `hasAnyReportTemplate()` methods. They recognize their respective tokens even when temporal execution is forbidden and return false for ordinary literal destinations. Unset Config launcher detection remains false. Preserve ReportFile's static `hasLauncherTemplate(path)`, `hasDateTemplate(path)`, and `hasTimestampTemplate(path)` methods, including false results for null and undefined inputs.

`ReportFile.expandPath(templatePath, options)` and `new ReportFile(reportFile, options)` retain launcher substitution with explicit launcher options. The compatibility boundary includes explicit options objects with or without a `date` field; it does not add an obligation for omission of the entire options argument. No broader input-type, unknown-variable execution, atomicity, durability, or stream-implementation guarantee is introduced.
