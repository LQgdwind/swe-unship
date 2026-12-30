#!/bin/bash
# [ENV-PATCH v1.0-fix1] e2e mixed-tree conciliation for milestone_G01_48bca0a.
#
# The evaluator runs this hook inside /testbed AFTER overlaying the agent's
# source snapshot (harness/e2e/evaluator.py, apply_patches.sh call site).
# The GT root Cargo.toml (always kept — snapshots carry only crates/ and src/)
# requires the `nu-protocol/sqlite` and `nu-cli/sqlite` features, which
# 0.106-vintage agent crates predate; cargo's resolver then rejects the mixed
# tree before compiling anything. Inject the missing feature declarations,
# guarded so GT overlays and already-migrated agent trees are untouched.
# Never touches test files or scored behavior.
set -u
cd /testbed 2>/dev/null || exit 0

inject_feature() {
    local manifest="$1" decl="$2"
    [ -f "$manifest" ] || return 0
    grep -qE '^sqlite[[:space:]]*=' "$manifest" && return 0
    if grep -q '^\[features\]' "$manifest"; then
        sed -i "/^\\[features\\]/a $decl" "$manifest"
    else
        printf '\n[features]\n%s\n' "$decl" >> "$manifest"
    fi
    echo "[apply_patches v1.0-fix1] injected '$decl' into $manifest"
}

inject_feature crates/nu-protocol/Cargo.toml 'sqlite = []'
inject_feature crates/nu-cli/Cargo.toml 'sqlite = ["reedline/sqlite", "nu-protocol/sqlite"]'
exit 0
