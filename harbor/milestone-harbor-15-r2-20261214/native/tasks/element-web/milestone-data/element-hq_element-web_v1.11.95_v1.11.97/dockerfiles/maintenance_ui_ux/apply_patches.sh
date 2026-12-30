#!/bin/bash
# [ENV-PATCH v1.0] per-eval port isolation for the playwright e2e webServer.
#
# The evaluator hook runs this inside /testbed after the snapshot overlay.
# playwright.config.ts hardcodes `npx serve -p 8080` (CI branch) and defaults
# baseURL to localhost:8080 — a fixed host port under --network host, so a
# busy 8080 (or any concurrent eval) deadlocks the webServer wait. Rewrite
# both spots to honor SWE_MILESTONE_EVAL_PORT (injected per evaluation by the
# evaluator alongside the docker socket). Guarded + idempotent; no-op when
# the env var is absent at test time (falls back to 8080); oracle files in
# the image are untouched — this edits only the eval-time working tree.
set -u
cd /testbed 2>/dev/null || exit 0
f=playwright.config.ts
[ -f "$f" ] || exit 0
if grep -q 'npx serve -p 8080 -L ./webapp' "$f"; then
    sed -i 's|npx serve -p 8080 -L ./webapp|npx serve -p ${SWE_MILESTONE_EVAL_PORT:-8080} -L ./webapp|' "$f"
    echo "[apply_patches v1.0] webServer port now honors SWE_MILESTONE_EVAL_PORT"
fi
if grep -q 'process.env\["BASE_URL"\] ?? "http://localhost:8080"' "$f"; then
    sed -i 's|process.env\["BASE_URL"\] ?? "http://localhost:8080"|process.env["BASE_URL"] ?? `http://localhost:${process.env.SWE_MILESTONE_EVAL_PORT ?? "8080"}`|' "$f"
    echo "[apply_patches v1.0] baseURL default now honors SWE_MILESTONE_EVAL_PORT"
fi
exit 0
