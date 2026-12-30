## Task Description

Retire the derived analytics layer of rule evaluation profiling in `github.com/open-policy-agent/opa/v1/rego`, while preserving raw rule observations and the adjacent public profile utilities. Consumers should continue to obtain evaluation and success counts, but the evaluator library should no longer calculate profile-level success rates, classify rules by outcome, select frequently evaluated rules, or aggregate statistics by package through the retired methods.

The change is limited to six methods on `*EvalProfile`, implemented in `v1/rego/profile.go`. Keep these methods callable with their existing signatures and replace their analytical behavior with neutral compatibility results. Update their production documentation comments to describe retirement and the replacement results. Preserve the existing package boundaries and build-tag behavior; do not revert or disable rule profiling.

## Requirement Changes

Replace the behavior of exactly these methods:

- `SuccessRate(rule string)` returns `0` without calculating a per-rule success rate. The requested path has no effect, whether tracked or untracked.
- `OverallSuccessRate()` returns `0` without aggregating observations across rules.
- `HotRules(minEvals int)` returns `nil` without selecting rules by evaluation frequency. The threshold has no effect, including zero and negative thresholds.
- `FailedRules()` returns `nil` without classifying unsuccessful rules.
- `SucceededRules()` returns `nil` without selecting successful rules.
- `PackageStats()` returns `nil` without grouping or aggregating statistics by package.

These replacement results apply to populated profiles, empty profiles, and nil `*EvalProfile` receivers. Every call must complete normally: retirement must not introduce panics, errors, or rejection of profiling options. A nil slice or map is required for each collection-returning method; an allocated empty collection is not equivalent.

This retirement does not extend to other methods that inspect, combine, compare, filter, or format raw observations. In particular, `RuleStat.SuccessRate()` remains a functioning per-statistic API, and `Packages()`, `FilterByPackage`, `Merge`, and `Summary` retain their existing behavior despite the retirement of `PackageStats()` and profile-level rates.

## Features to Preserve

Keep profiling opt-in through `EvalRuleProfile(bool)` for prepared evaluation and `EnableRuleProfile(bool)` for direct `Rego.Eval` evaluation. Successful supported rule evaluations with profiling enabled continue to expose a non-nil `Result.Profile`, including on each result of multi-result rule queries. A successful prepared evaluation without profiling continues to leave `Profile` nil. An otherwise valid rule query that is undefined because its rule does not succeed continues to return an empty `ResultSet` without an evaluation error, including when profiling is enabled. No accessible profile is required when there are no results. These boundaries do not add profiling support to other evaluation modes or backends.

Preserve raw counts keyed by fully qualified rule path. Every rule entered during evaluation remains represented, including unsuccessful rule attempts within a successful query. `Evals` counts rule entries, and `Successes` counts successful rule exits. Multiple definitions contribute under their shared rule path, once per entered definition; observations from rules in different packages remain available.

Retain these adjacent public operations and their semantic boundaries:

- `Stat` returns the tracked `*RuleStat`, or nil for an untracked path or nil receiver. `RulePaths` returns sorted tracked paths, or nil for an empty or nil profile. `ContainsRule` reports membership and returns false for a nil receiver.
- `RuleStat.SuccessRate()` returns the floating-point ratio `Successes/Evals`, or `0` for zero evaluations or a nil receiver. A non-nil zero-evaluation statistic must remain safe to use.
- `Packages()` returns sorted unique package names extracted from tracked rule paths and returns nil for a nil receiver. `FilterByPackage` retains package-prefix matching and deep-copied statistics, returns an empty profile when nothing matches, and returns nil for a nil receiver.
- `Merge` retains the union of paths and sums both counts for overlapping paths. With one nil operand it returns the non-nil operand itself; with both operands nil it returns nil.
- `Equal` retains structural comparison of paths and counts. Two nil profiles are equal; nil and non-nil profiles are unequal. `Diff` retains added, removed, and changed observations, with count deltas calculated as the other profile minus the receiver. It returns nil when both profiles are nil. Empty change fields remain nil maps, self-comparison reports no changes, and a nil `ProfileDiff` reports no changes through `HasChanges()`.

Preserve caller-supplied modern query tracing alongside profiling through `EvalQueryTracer` and `topdown.NewBufferTracer()`. Supported successful complete-rule evaluation continues to provide rule `Enter` and `Exit` events while retaining accurate raw counts. Rule nodes remain identifiable through exported `*ast.Rule` nodes and their public paths. No complete trace ordering or timing contract is added.

## API Contract

Retain these signatures in the v1 `rego` package:

- `func (p *EvalProfile) SuccessRate(rule string) float64` — always returns `0`.
- `func (p *EvalProfile) OverallSuccessRate() float64` — always returns `0`.
- `func (p *EvalProfile) HotRules(minEvals int) []string` — always returns nil.
- `func (p *EvalProfile) FailedRules() []string` — always returns nil.
- `func (p *EvalProfile) SucceededRules() []string` — always returns nil.
- `func (p *EvalProfile) PackageStats() map[string]*RuleStat` — always returns nil.

Keep `EvalProfile.Stats` as `map[string]*RuleStat`, `RuleStat.Evals` and `RuleStat.Successes` as integers, and `Result.Profile` as `*EvalProfile`. Preserve the existing preparation and evaluation signatures and their `ResultSet` and `error` return types without changing the profiling boundaries described above.

Retain the existing textual formats. `EvalProfile.String()` starts with `Profile:` followed by a newline, then sorted, newline-terminated lines of the form `  <path>: evals=<count> successes=<count>`. An empty profile uses the indented `(none)` line; a nil receiver returns `<nil>`. `RuleStat.String()` returns `evals=<count> successes=<count>`, or `<nil>` for a nil receiver. `Summary()` returns `profile: <count> rules, <count> evals, <count> successes`, or `profile: disabled` for a nil receiver.

Preserve `ResultSet.Allowed()` specifically: it returns true only for exactly one result containing exactly one expression whose value is boolean true, with no bindings. False values, non-boolean values, and bound results must not be treated as allowed. Profile attachment must not alter this decision.
