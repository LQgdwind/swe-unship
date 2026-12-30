#!/usr/bin/env bash
set -euo pipefail

cd /testbed

# Evaluator-owned Go manifest closure for grafted END tests (legacy snapshots).
#
# When a legacy snapshot (no integrity sidecar; agent manifest edits were never
# captured) is evaluated on the START fallback base, the evaluator grafts the
# END tag's authoritative tests onto a START-era go.mod. Those tests may need
# modules (goleak, gock, ...) that START does not yet declare, and the offline
# container cannot `go mod tidy`. Backfill ONLY the require lines whose module
# path is missing from the working go.mod, taking versions from the END
# manifest, plus the matching go.sum entries. Version conflicts also align to
# END: under a legacy snapshot the working go.mod is the checked-out tag's own
# (agent manifest edits were never captured), so a START-era version pin does
# not represent any agent decision, while the END require set is the compile
# contract of the grafted END tests. Constraints:
#   - never run `go mod tidy` (offline; it would also rewrite the module graph
#     beyond the END contract)
#   - never remove a require the working tree declares beyond END's version
#   - fresh (non-legacy) snapshots are untouched: their manifests are
#     agent-authoritative via the exact projection + closure machinery.

if [[ "${SWE_MILESTONE_LEGACY_SNAPSHOT:-0}" != "1" ]]; then
    echo ">>> go.mod backfill: fresh snapshot - no-op"
    exit 0
fi

mid="${SWE_MILESTONE_ID:?SWE_MILESTONE_ID not provided by evaluator}"
end_tag="milestone-${mid}-end"

# Pure-local go operations only.
export GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local GOFLAGS=

if [[ ! -f go.mod ]]; then
    echo ">>> go.mod backfill: no go.mod at repo root - nothing to do"
    exit 0
fi
if ! git rev-parse -q --verify "refs/tags/${end_tag}" >/dev/null; then
    echo "!!! go.mod backfill: END tag ${end_tag} missing" >&2
    exit 1
fi

# Toolchain-generation alignment. Legacy agents ran on newer Go toolchains
# and bumped the go directive in their never-captured go.mod; the evaluation
# toolchain then refuses newer language features under -mod=readonly against
# the tag's stale directive ("updates to go.mod needed"). Align the directive
# UP (never down) to the evaluation toolchain's language version — a pure
# metadata change, backward compatible for GT sources and tests.
tool_lang=$(go env GOVERSION 2>/dev/null | sed -E 's/^go([0-9]+\.[0-9]+).*/\1/')
cur_lang=$(awk '$1=="go"{print $2; exit}' go.mod)
if [[ -n "$tool_lang" && -n "$cur_lang" && "$cur_lang" != "$tool_lang" ]]; then
    highest=$(printf '%s\n' "$cur_lang" "$tool_lang" | sort -V | tail -1)
    if [[ "$highest" == "$tool_lang" ]]; then
        go mod edit -go="$tool_lang"
        echo ">>> go.mod backfill: go directive ${cur_lang} -> ${tool_lang} (eval toolchain alignment)"
    fi
fi

gt_mod=$(mktemp)
gt_sum=$(mktemp)
git show "${end_tag}:go.mod" > "$gt_mod"
git show "${end_tag}:go.sum" > "$gt_sum" 2>/dev/null || : > "$gt_sum"

# Print "module version" pairs from a go.mod's require directives.
requires() {
    awk '
        /^require[ \t]*\(/ { inblock = 1; next }
        inblock && /^\)/   { inblock = 0; next }
        inblock && NF >= 2 { print $1, $2 }
        /^require[ \t]+[^ \t(]/ { print $2, $3 }
    ' "$1"
}

declare -A have=()
while read -r m v; do
    [[ -n "$m" ]] && have["$m"]="$v"
done < <(requires go.mod)

added=0
aligned=0
while read -r m v; do
    [[ -z "$m" ]] && continue
    cur="${have[$m]:-}"
    if [[ -z "$cur" ]]; then
        go mod edit -require="${m}@${v}"
        echo ">>> go.mod backfill: +require ${m} ${v} (from ${end_tag})"
        added=$((added + 1))
    elif [[ "$cur" != "$v" ]]; then
        go mod edit -require="${m}@${v}"
        echo ">>> go.mod backfill: ~require ${m} ${cur} -> ${v} (align to ${end_tag})"
        aligned=$((aligned + 1))
    fi
done < <(requires "$gt_mod")

if (( added + aligned == 0 )); then
    echo ">>> go.mod backfill: no missing/misaligned requires - no-op"
    exit 0
fi

# go.sum: append the END entries the working sum lacks. go.sum is
# order-insensitive and superfluous entries are harmless, so the whole
# missing-line set is safe to add wholesale.
touch go.sum
new_sum_lines=$(comm -13 <(sort -u go.sum) <(sort -u "$gt_sum") || true)
sum_count=0
if [[ -n "$new_sum_lines" ]]; then
    printf '%s\n' "$new_sum_lines" >> go.sum
    sum_count=$(printf '%s\n' "$new_sum_lines" | wc -l)
fi
echo ">>> go.mod backfill: ${added} require(s) injected, ${aligned} aligned, ${sum_count} go.sum line(s) appended"
