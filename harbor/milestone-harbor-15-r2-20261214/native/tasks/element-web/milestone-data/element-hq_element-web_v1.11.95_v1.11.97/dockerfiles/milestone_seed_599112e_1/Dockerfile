# syntax=docker/dockerfile:1.4

# Formal v1.0 repair overlay for milestone_seed_599112e_1.
#
# v0.93 is the frozen pre-release parent: it already contains Chromium,
# serve@14.2.5, and an ignored /testbed/config.json for Playwright web-server
# readiness. The repository-wide base-offline image owns the union Yarn cache.
ARG SOURCE_IMAGE=swe-milestone/element-hq_element-web_v1.11.95_v1.11.97__milestone_seed_599112e_1:v0.93
ARG CLOSURE_IMAGE=swe-milestone/element-hq_element-web_v1.11.95_v1.11.97__base-offline:v1.0
ARG BROWSER_IMAGE=evoclaw-immutable/milestone-parent:sha256-6c1d8b4cbcf21f26b762d7037605b3a478d6df3d6f5aa889037682b18328c0dc

FROM ${CLOSURE_IMAGE} AS closure
FROM ${BROWSER_IMAGE} AS browsers
FROM ${SOURCE_IMAGE}

# END declares @element-hq/element-web-playwright-common@^1.1.5, but the
# original milestone image retained START's node_modules and therefore could
# not collect any Playwright suites. Materialize END's frozen lockfile from the
# sealed union cache, validate collection, then return the released image to
# the START tag expected by both the agent runner and baseline runner.
RUN --mount=type=bind,from=closure,source=/usr/local/share/.cache/yarn/v6,target=/usr/local/share/.cache/yarn/v6,readonly \
    cd /testbed && \
    git checkout -q -f milestone-milestone_seed_599112e_1-end && \
    yarn install --offline --frozen-lockfile && \
    node -e "const p=require('@element-hq/element-web-playwright-common/package.json'); if(p.version!=='1.1.5') process.exit(1)" && \
    env -u CI npx playwright test --list --project=Chrome > /tmp/playwright-list.txt && \
    grep -Eq '^Total: [1-9][0-9]* tests in [1-9][0-9]* files$' /tmp/playwright-list.txt && \
    git checkout -q -f milestone-milestone_seed_599112e_1-start && \
    test -s /testbed/config.json && \
    command -v serve >/dev/null && \
    rm -f /tmp/playwright-list.txt

# END's frozen lockfile resolves Playwright 1.51.1 / Chromium revision 1161,
# while the original milestone image only carried revision 1155. Reuse the
# already-validated browser payload from an immutable image in this same repo
# release line; no browser download is performed during this build.
COPY --from=browsers /root/.cache/ms-playwright/chromium-1161 /root/.cache/ms-playwright/chromium-1161
RUN test -x /root/.cache/ms-playwright/chromium-1161/chrome-linux/chrome

# Evaluator and baseline runs use host networking for testcontainers. Patch the
# upstream fixed port 8080 to the unique per-run port supplied by the harness.
COPY apply_patches.sh /usr/local/bin/apply_patches.sh
RUN chmod 0755 /usr/local/bin/apply_patches.sh
