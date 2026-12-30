#!/bin/bash
# [ENV-PATCH v1.0] Per-run port isolation for the Playwright web server.
#
# Both the evaluator and the milestone baseline runner execute this hook after
# switching Git state. It changes environment wiring only; no oracle/test files
# are modified. The rewrite is guarded and idempotent.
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
