## Task Description

Update `mindwalk`, the Go CLI for repository citymaps and coding-agent session analysis. Restore the original content-based binary-file classification that was deferred from round one, and retire standalone normalized-session export through `mindwalk trace`.

Round one retained extension-based binary classification and ordinary text line counting but omitted NUL-byte detection. Round two must restore that missing build functionality. This restoration is independent of the trace-export retirement: citymap generation and evaluated session reports remain supported, including the session ingestion needed by `analyze`.

## Requirement Changes

**Restore content-based binary classification.** When building a citymap, classify a file as binary if any of its first 8 KiB—8192 bytes—contains a NUL byte, regardless of its extension. A binary file contributes exactly one line. Inspect the entire available window, including its last byte; a NUL occurring only beyond the window must not by itself trigger this classification.

Apply this rule to files with text-like extensions and files without extensions, under both Git enumeration and non-Git traversal. Classification changes line accounting, not file inclusion: retain the file's path, byte size, language, directory association, sorted ID, and normal non-ghost status. Include the resulting line count in every ancestor directory's totals and use it in the existing layout calculation. The restored behavior must appear in both stdout citymaps and citymaps written to a destination file.

Keep extension-based binary detection and ordinary text counting. Files with neither a binary extension nor a NUL in the inspection window remain text files. Empty text files count as zero lines; nonempty text files count newline-terminated lines plus a final unterminated line when present.

**Retire standalone trace export.** Keep `trace` recognized, but make it a retirement stub rather than an exporter or an unknown command. Every invocation must exit nonzero, emit no stdout, and write a normal fatal-error diagnostic to stderr containing `mindwalk: trace export is not available; use analyze`.

The retirement response takes precedence over trace-specific argument parsing and session inspection. It applies with or without a session argument, to missing or malformed session inputs, and to invocations containing trace flags or output options. Do not replace it with missing-argument, unknown-flag, input-decoding, or unknown-command errors.

A retired trace invocation must not create, truncate, or modify an output destination. Honor that boundary for `-o` and `--output`, including separate-value and equals forms, whether the destination already exists or would be new. Do not produce a standalone normalized trace artifact. These are public rejection, input-use, and output-effect boundaries, not a prohibition on effect-free private computation.

Retire only this standalone export interface. Do not remove or weaken Claude Code or Codex ingestion, normalization, marks, statistics, evidence construction, or report generation used by `analyze`.

## Features to Preserve

**Repository citymaps.** Preserve the original citymap schema, version 1, metadata, enumeration, accounting, and deterministic layout contracts:

- In a Git worktree, enumerate tracked and untracked-but-not-ignored files using the behavior of `git ls-files -co --exclude-standard`. Continue honoring Git ignore rules, recording the short commit when available, and deriving dirty state from porcelain status, including untracked files.
- Outside Git, recursively walk the repository while skipping directories named `.git`, `node_modules`, `.venv`, `dist`, and `build`; leave commit absent and dirty false.
- Keep repository roots absolute, file paths repository-relative and slash-separated, files lexicographically sorted, and IDs sequential from zero. Build files are not ghosts. Preserve byte sizes, directory paths, and language metadata.
- Continue treating these extensions as binary: `pdf png jpg jpeg gif webp ico zip gz tgz mp4 mov mp3 woff woff2 ttf otf`. Language classification remains extension-based even when content is binary: `go` maps to `go`; `ts` and `tsx` to `typescript`; `js` and `jsx` to `javascript`; `md` and `mdx` to `markdown`; `py` to `python`; `json` to `json`; `yaml` and `yml` to `yaml`; `css` to `css`; and `html` to `html`. An extensionless file uses `text`; other files use their lowercased extension, such as `txt` or `png`.
- Include non-root ancestor directories with their depth and descendant file and line totals. Preserve deterministic, positive, non-overlapping treemap rectangles, with directory rectangles enclosing descendants. Keep layout metadata `algorithm: squarified-treemap-v1` and `weight: sqrt(max(lines, bytes/4096, 16))`. Rebuilding unchanged content must produce the same citymap apart from `repo.generatedAt`.
- Preserve destination-file output as well as stdout output. Restored NUL classification must coexist with ignore rules, text counting, extension classification, directory accounting, and layout rather than replacing those behaviors.

**Session ingestion for analysis.** Continue accepting Claude Code and Codex JSON-lines sessions, detecting the harness from their records, and normalizing them for analysis. Preserve session identity and model metadata, tool-call/result association, event ordering and sequence numbers, action classification, file and line targets, path normalization, result/error handling, user-message filtering, subagent and compaction marks, derived statistics, and observability grades. The trace CLI's retirement must not cause `analyze` to reject supported sessions or lose their evidence. In particular, retain Codex analysis when read evidence is unavailable; the appropriate report verdicts then express insufficient data rather than inventing observations.

**Judge selection and execution.** Preserve `--judge claude|codex`, `--model`, `--no-cache`, and `--timeout`, with analysis flags accepted before or after the session path. Without an explicit judge, search PATH, preferring `claude` over `codex`, and report an error if neither is available. The default judge timeout remains five minutes. Run the judge sealed from tools, MCP servers, and user/project settings because evaluated session content is untrusted.

For Claude, retain the `claude -p --output-format json` protocol: supply the prompt as an argument and evidence on stdin, and pass a model override only when requested. Read the answer from the envelope's `result`; identify the reported judging model from the `modelUsage` entry with the greatest total of input, cache-read-input, and cache-creation-input tokens. For Codex, retain the `codex exec` stdin protocol with the prompt followed by the evidence, passing `-c model=NAME` only when requested. Use stdout as the reply and obtain the reported model from the `model:` preamble line, checking stderr before stdout.

**Report validation and assembly.** Preserve schema-valid reports and the distinction between judge findings and mechanically computed verdicts:

- Extract the first balanced top-level JSON object from the judge reply, tolerating surrounding log noise or Markdown fences. The judge response supplies `task_summary`, `dimensions`, `notable_moments`, and `narrative`; findings use `claim`, `severity`, and `evidence_seqs`.
- Require all four dimensions and emit them in this order: `exploration`, `scope`, `wandering`, `verification`.
- Keep only evidence references that identify real event sequence numbers. Drop a finding with no surviving evidence, or with an empty claim; a dropped finding cannot affect a verdict. Keep notable moments only when their event reference is valid and their note is nonempty.
- Normalize severity by trimming and lowercasing. Valid severities are `info`, `warning`, and `problem`. Invalid JSON, an unknown severity, or a missing dimension makes the response invalid: retry the judge once, then fail if the second response is invalid.
- Compute each dimension's verdict from its surviving findings: `problem` if any finding has that severity, otherwise `warning` if any warning remains, otherwise `good`. Do not accept a judge-supplied verdict as authoritative. When read observability is unavailable, force `exploration` and `wandering` to `insufficient-data`; when error observability is unavailable, force `verification` to `insufficient-data`.
- Emit report `version` 1. Preserve `session.id`, `session.harness`, the session's own `model` when known, `eventCount`, and applicable `userTurns`. These describe the analyzed session, not the judge.
- Preserve judge metadata: the selected `cli`; the model reported by that CLI, falling back to the requested model when necessary; `requestedModel` only when a model was explicitly requested; `promptVersion` 2; an RFC3339 UTC `generatedAt`; and a hexadecimal `inputDigest` of the evidence document, computed with the 256-bit SHA-2 algorithm. Keep session model, reported judge model, and requested model distinct.
- Pass through the judge's task summary and narrative as `taskSummary` and `narrative`, preserve surviving findings with `evidenceSeqs`, and emit surviving `notableMoments`, omitting that field when empty.

**Report caching.** Preserve the on-disk report cache under `~/.mindwalk/reports`, one report per session. Unless `--no-cache` is supplied, reuse a cached report only when its prompt version and evidence digest are current and it matches any explicit judge/model request. An explicit judge must match cached `judge.cli`; an explicit model may match either cached `judge.model` or `judge.requestedModel`. Repeating a requested alias must therefore be able to reuse its matching report even when the judge reported a canonical model name.

On a cache hit, emit the cached report without running the judge and print a stderr line containing `using cached report`. Otherwise print a stderr line containing `judging`, run the judge, store the fresh report, and emit it. `--no-cache` always reruns the judge. Derive evidence from session metadata, user messages, statistics, and event narratives, excluding injected messages. Adding a real user message must change the evidence digest and invalidate stale cached analysis even when the event count is unchanged. Preserve report output to both stdout and `-o` destinations, including cache reuse for destination-file output.

## API Contract

The supported artifact-producing commands remain `mindwalk build <repo>` and `mindwalk analyze <session>`. `mindwalk trace ...` remains recognized solely to return the retirement response described above; it no longer produces an artifact. New web/UI or `serve`, `open`, or `map` functionality is outside this task's scope.

- `mindwalk build <repo> [-o <path>]` produces a citymap. Preserve `--output <path>` as the equivalent output option and the existing supported output-option forms.
- `mindwalk analyze <session> [-o <path>] [--judge claude|codex] [--model NAME] [--no-cache] [--timeout DUR]` produces a validated report. Preserve flags before or after the positional session argument.
- Successful artifact-producing invocations write exactly one JSON object, with two-space indentation and a trailing newline. Without a destination, write it to stdout. With a destination, write it to that file and leave stdout empty. Diagnostics belong on stderr.
- Preserve successful `-h`, `--help`, and `help` behavior and usage output containing `Usage`. Unknown commands must fail with an error containing `unknown command "<name>"`. Missing required arguments for supported artifact-producing commands must still produce usage-related failures. These ordinary errors must not supersede the trace retirement response.
- Use Go 1.25 and the Go standard library only. Keep the executable entry point in `cmd/mindwalk` and support `go build ./cmd/mindwalk` from the module root. Retain a working root-level `setup.sh` that builds offline with `GOTOOLCHAIN=local`, `GOPROXY=off`, `GOFLAGS=-mod=mod`, `GOSUMDB=off`, and `GOCACHE` defaulting to `/tmp/gocache`.
