## Task Description
Complete the deferred unified-stream behavior of `helm get manifest` and retire the filesystem-export CLI options of `helm template`.

Start from the supplied first-round completion. Template rendering and install/upgrade dry-runs already produce unified manifest streams. The original requirement for get-manifest stream assembly was deferred: that command currently prints the stored manifest directly, without merging separately stored hooks. Implement that requirement now while preserving the completed behavior of the other commands.

The template change makes rendering stream-only at the CLI, allowing callers to review, transform, or publish the stream separately. It does not remove action-layer output-directory APIs or filesystem facilities elsewhere in Helm.

## Requirement Changes
Implement unified output for `helm get manifest`:

- Include ordinary resources and hooks in one manifest stream, ordered lexicographically by full `Source` path rather than Kubernetes resource kind.
- At a shared Source path, emit hooks before non-hook resources. Preserve document order within each group; the hook-first rule takes precedence over interleaving hooks and ordinary resources at that path.
- Support legacy releases whose hooks are stored separately from their manifest, as well as releases produced by install or upgrade whose manifest already contains hooks.
- Do not emit an additional copy of a hook merely because the same document appears in both the stored manifest and the separate hook collection. Preserve genuinely repeated documents rather than globally deduplicating the stream.
- Apply these rules to the selected release revision, including an explicitly requested `--revision`.

Remove support for both filesystem-publication options on `helm template`:

- Reject `--output-dir`, including an explicitly empty value supplied as `--output-dir=`.
- Reject `--release-name`, whether supplied with `--output-dir` or independently. Explicit `--release-name=false` must also fail.

These options are removed, not deprecated or silently ignored. Their presence must produce a normal command error with a nonzero process exit status and a diagnostic on stderr, not a panic or runtime failure. Exact diagnostic wording is not prescribed. Combining a retired option with `--include-crds` does not make the invocation valid.

Rejected export invocations must not publish rendered files. An initially nonexistent requested export destination must remain absent. This is an observable rejection and filesystem-publication boundary, not a prohibition on effect-free private computation.

## Features to Preserve
Without either retired option, `helm template` must continue rendering successfully to stdout with its existing unified-stream behavior:

- Sort documents lexicographically by full Source path, including subchart paths and nested template directories.
- Preserve rendered top-to-bottom document order within each template, including interleaved hook and ordinary documents. The get-manifest hook-first rule must not be applied to template output.
- Include hooks exactly once under the existing default rendering behavior, rather than appending a separate hook block.
- Preserve YAML document separators and source headers, and end template output with a newline.

Keep positional release-name support. Removing the `--release-name` option must not remove or reinterpret the positional `NAME` argument.

Keep CRD inclusion opt-in for stdout rendering. With `--include-crds`, include CRDs from the chart's CRD directory alongside ordinary resources. Without that option, omit those CRDs while retaining ordinary resources.

Preserve exact-path `--show-only` selection: include the selected template's rendered resources and source headers while excluding unselected templates. This task adds no new glob-matching or missing-path diagnostic requirements.

Preserve unified output for `helm install --dry-run` and `helm upgrade --dry-run`, including hooks and full-Source-path ordering. Each dry-run must present a single `MANIFEST` section without extra trailing blank lines. Upgrade dry-run output must not include the `Happy Helming!` success line. Keep existing template-function API behavior unchanged.

## API Contract
The affected public interfaces are `helm get manifest RELEASE [--revision REVISION]` and `helm template [NAME] [CHART]`.

Get-manifest output must satisfy the completed merging, ordering, revision-selection, and duplicate-handling requirements above without requiring a new flag. Preserve its existing argument handling and command-error behavior.

Template invocations without the retired options retain their existing argument handling and stdout results. `--include-crds` and `--show-only` remain supported. Exact-path selection uses existing chart-relative selection paths; emitted source headers retain full Source paths.

The removal boundary is limited to the template command's `--output-dir` and `--release-name` CLI options. Do not broaden it into retirement of action-layer output-directory fields, exported Go APIs, shared file-writing helpers, or their other callers. Private helpers and unused imports need not be retained merely for compatibility. No replacement export API, new output-mode flag, or exported Go signature change is required.
