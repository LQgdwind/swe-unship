## Task Description

Retire local-action runtime-definition audits in actionlint while preserving metadata discovery, decoding, caller validation, and downstream output typing. Local action metadata must remain useful when runtime assets are generated later or unavailable in a sparse checkout.

This change removes runtime-authoring diagnostics, not local-action support or workflow validation. Keep the existing action-pinning feature and its configuration and CLI behavior intact. Workflows with unrelated problems must still report those problems without also reporting the retired runtime issues.

## Requirement Changes

Apply the retirement by default, without requiring an option or diagnostic suppression:

- Do not diagnose missing or unrecognized `runs.using`, including unsupported Node runtime versions.
- Do not require JavaScript `main`, Docker `image`, or composite `steps` based on runtime selection.
- Do not check whether assets referenced by JavaScript `main`, `pre`, or `post`, or Docker `image`, `pre-entrypoint`, `entrypoint`, or `post-entrypoint` exist.
- Do not require `pre` when `pre-if` is supplied, or `post` when `post-if` is supplied.
- Remove runs-property compatibility auditing based solely on JavaScript, Docker, or composite runtime family. Do not replace it with another runtime-family compatibility policy.
- Do not require a local Docker image file to have basename `Dockerfile`.

These conditions must neither generate diagnostics nor prevent successfully decoded metadata from participating in retained checks. The retirement applies equally when runtime conditions occur alone and when identifying-metadata, caller-input, or expression problems are present.

Retain the existing YAML decoding boundaries. Accepting runtime-incomplete definitions does not mean accepting malformed YAML or unsupported field shapes. In particular, `inputs` and `outputs` retain their mapping requirements, and supplied `runs.steps` retains its sequence shape requirement. Workflow syntax validation is unchanged.

## Features to Preserve

Continue discovering local metadata through both `action.yaml` and `action.yml`, with the existing discovery precedence and repository-relative resolution. Missing local metadata remains accepted rather than becoming a new missing-action diagnostic. Malformed metadata must still produce loading or decoding diagnostics; no new decoder wording or error class is required.

Keep the following metadata and caller behavior, including for incomplete or unknown runtimes and absent runtime assets:

- Missing `name` and `description` remain independently diagnosed as action problems.
- Validate supplied branding icons and colors against the existing supported sets, accepting supported values and rejecting unsupported ones.
- Preserve the metadata diagnostic for a deprecated input whose supplied `deprecationMessage` is empty.
- Diagnose unknown supplied inputs, omitted required inputs without defaults, and use of deprecated optional inputs. Correctly supplied supported required inputs remain accepted. Preserve case-insensitive input matching and default-value semantics. Supplying a deprecated required input does not itself produce a deprecation-use diagnostic.
- Available declared output names continue typing downstream expressions. Declared references remain accepted, while undeclared references remain expression diagnostics where output checking is enabled. An unrelated input problem must not invalidate declared output typing.

Preserve action pinning for step actions and job-level reusable workflows, including references with subpaths. The rule remains disabled when `action-pinning` is absent or null unless enabled by a matching per-path entry or CLI override. An empty configuration object enables it at default level `semver`, with no exemptions. The ordered levels are:

- `major-minor`: accepts `vMAJOR.MINOR`, exact semantic-version tags, and full commit references.
- `semver`: accepts complete `vMAJOR.MINOR.PATCH` tags, including supported prerelease and build-metadata suffixes, and full commit references.
- `commit-sha`: accepts only full 40-character lowercase hexadecimal commit references.

Stricter references satisfy weaker policies. Major-only tags, branch references, and `latest` do not satisfy these levels. Short or uppercase commit hashes do not satisfy `commit-sha`. A semantic-version prefix followed by unsupported trailing content or an extra numeric component is not an exact semantic version and must not pass either version-based policy merely because of its prefix.

Local references beginning with `./`, Docker references beginning with `docker://`, and run steps remain outside pinning checks. Skip references whose action or workflow name is expression-derived. For a literal name with a dynamic version, emit one `action-pinning` diagnostic for that occurrence identifying the dynamic or expression-derived ref and explaining that its pinning cannot be verified or confirmed. Reusable-workflow diagnostics must identify their workflow category. Independent expression diagnostics remain possible.

Preserve `allowed-owners`, `allowed-actions`, `denied-owners`, and `denied-actions`. Global lists and lists from all matching path configurations merge by union. Allowed-owner matching is case-insensitive. Repository entries apply at the owner/repository boundary, including subpath actions and reusable workflows. Denials take precedence over allowances by revoking exemptions, not by prohibiting correctly pinned references. Unaffected references retain their exemptions, and path-specific denials do not affect nonmatching paths.

Per-path `action-pinning` entries may enable the rule independently and strengthen or relax the global level. Preserve existing glob matching, including recursive patterns. `-action-pinning-level` enables the rule and overrides global and per-path levels only; it must not discard allowances or denials. Keep known-action suggestions grounded in a specific version present in the existing known-actions data, without requiring a particular sentence or latest-version selection.

Preserve configuration parsing, self-hosted runner configuration, general workflow linting, job-identifier validation, and existing external-analyzer and output options.

## API Contract

Preserve existing public Go signatures and result shapes, including `NewLinter`, `LinterOptions`, the `Linter` linting methods, and `Command.Main`. Linting methods continue returning diagnostic collections separately from fatal Go errors. Preserve `ParseConfig([]byte) (*Config, error)` and public configuration-file loading through `LinterOptions.ConfigFile`; malformed configuration returns an error rather than a pinning lint diagnostic.

Validate global and per-path pinning configuration. Reject unsupported levels, empty list entries, owner entries containing slashes, and malformed action entries. Action entries require exactly nonempty owner and repository components, without a version qualifier, trailing slash, or additional path components.

Keep `actionlint [FLAGS] [FILES...] [-]`: explicit files, stdin, and repository discovery without file arguments retain their existing behavior. Otherwise valid workflows containing only retired runtime conditions return status 0 with no diagnostics. Retained lint problems, including pinning violations, return status 1 without fatal stderr. Unknown options fail parsing with status 2. Fatal creation or checking errors use status 3. An invalid value for recognized `-action-pinning-level` must fail with status 2 or 3, nonempty stderr, and no `action-pinning` lint diagnostic; validation placement is not prescribed.

Preserve diagnostic formatting, one-line output, template-based JSON output, source attribution, and filtering. Positions remain 1-based and identify the relevant source location. Within a workflow, diagnostics remain ordered by position, with the existing message tie-break behavior. Ignoring one diagnostic must not suppress unrelated diagnostics. In mixed workflows, return the retained diagnostic collection without any retired runtime-definition diagnostics.
