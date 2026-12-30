#!/bin/bash
# [ENV-PATCH v1.0-fix1] e2e mixed-tree conciliation for milestone_core_development.4.
#
# Runs inside /testbed after the agent snapshot overlay (evaluator hook).
# This milestone IS the 0.106->0.107 version-bump/dep-migration work, and the
# snapshot policy drops the agent's root-Cargo.toml half of it (snapshots carry
# only crates/ + src/), so the GT root always confronts agent-vintage crates:
#   (1) root path-deps pin version = "0.107.1" -> agent crates are 0.106.0;
#   (2) root sqlite feature closure references nu-protocol/sqlite, nu-cli/sqlite
#       which pre-migration agent crates lack;
#   (3) root pins ureq =3.0.12, while half-migrated agent trees still reference
#       the ureq-2 feature name "ureq/tls" (fully migrated trees use
#       "ureq/rustls" and keep ureq 3).
# All steps are guarded/idempotent; on a GT overlay (empty tar) steps 2-3 are
# no-ops and step 1 only drops redundant path-dep version checks.
# Never touches test files or scored behavior.
set -u
cd /testbed 2>/dev/null || exit 0

# (1) path-dep version pins: path resolution does not need them
sed -i -E '/path = "\.\/crates\//s/, version = "[^"]*"//' Cargo.toml

# (2) sqlite feature declarations expected by the root closure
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

# (3) ureq vintage conciliation: only when the overlaid tree still speaks ureq-2
if grep -q '"ureq/tls"' crates/nu-command/Cargo.toml 2>/dev/null && \
   grep -qE '^ureq = .*version = "=?3' Cargo.toml; then
    sed -i 's|^ureq = .*|ureq = { version = "2.12.1", default-features = false, features = ["socks-proxy"] }|' Cargo.toml
    echo "[apply_patches v1.0-fix1] pinned root ureq to 2.12.1 (agent tree references ureq/tls)"
fi
exit 0
