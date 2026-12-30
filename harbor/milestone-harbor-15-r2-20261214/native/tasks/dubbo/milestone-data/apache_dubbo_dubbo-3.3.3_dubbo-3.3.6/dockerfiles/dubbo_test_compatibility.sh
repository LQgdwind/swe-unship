#!/usr/bin/env bash
set -euo pipefail

cd /testbed

observation_utils="dubbo-metrics/dubbo-tracing/src/test/java/org/apache/dubbo/tracing/utils/ObservationConventionUtils.java"
mutiny_client_calls_test="dubbo-plugin/dubbo-mutiny/src/test/java/org/apache/dubbo/mutiny/MutinyClientCallsTest.java"

if [[ ! -f "$observation_utils" ]]; then
    echo "ERROR: Micrometer test compatibility target is missing: $observation_utils" >&2
    exit 44
fi

# Micrometer 1.13.x stores KeyValues in a private `keyValues` field, while
# 1.14+ uses a private `sortedSet` field plus a logical length.  The benchmark
# test must observe KeyValues through its stable public Iterable contract
# instead of depending on either implementation detail.
if grep -Eq 'KeyValues\.class\.getDeclaredField\("(keyValues|sortedSet)"\)' "$observation_utils"; then
    sed -E -i \
        -e '/^import java\.lang\.reflect\.Field;$/d' \
        -e '/Field f = KeyValues\.class\.getDeclaredField/,+2d' \
        -e 's/for \(KeyValue keyValue : kv\)/for (KeyValue keyValue : keyValues)/' \
        "$observation_utils"
fi

# Removing the java.lang.reflect import leaves two adjacent blank lines
# between the Dubbo and Micrometer import groups.  Normalize only that exact
# boundary; changing broader whitespace here could hide unrelated formatting
# defects in the benchmark source.
sed -i \
    '/^import org\.apache\.dubbo\.rpc\.Invoker;$/ {
        N
        N
        N
        s/\n\n\nimport io\.micrometer\.common\.KeyValue;/\n\nimport io.micrometer.common.KeyValue;/
    }' \
    "$observation_utils"

# Fail closed if the upstream helper changes shape.  A silent no-op would
# reproduce the version-specific false failures this patch is meant to remove.
if grep -q 'KeyValues\.class\.getDeclaredField' "$observation_utils"; then
    echo "ERROR: ObservationConventionUtils still reflects into KeyValues" >&2
    exit 45
fi
if grep -q '^import java\.lang\.reflect\.Field;' "$observation_utils"; then
    echo "ERROR: stale java.lang.reflect.Field import remains" >&2
    exit 46
fi
if ! grep -Fq 'for (KeyValue keyValue : keyValues)' "$observation_utils"; then
    echo "ERROR: ObservationConventionUtils does not use the public KeyValues iterator" >&2
    exit 47
fi
import_window=$(
    sed -n \
        '/^import org\.apache\.dubbo\.rpc\.Invoker;$/,/^import io\.micrometer\.common\.KeyValue;$/p' \
        "$observation_utils"
)
expected_import_window=$'import org.apache.dubbo.rpc.Invoker;\n\nimport io.micrometer.common.KeyValue;'
if [[ "$import_window" != "$expected_import_window" ]]; then
    echo "ERROR: ObservationConventionUtils import boundary is not Spotless-compatible" >&2
    printf '%s\n' "$import_window" >&2
    exit 48
fi

echo ">>> Dubbo test compatibility patch applied successfully"

# The Mutiny negative-path test deliberately feeds an exception into the
# candidate implementation.  An implementation that drops that exception
# leaves Mutiny's indefinite await blocked forever.  Surefire's fork timeout is
# not a reliable assertion boundary: depending on fork shutdown timing it can
# either omit this test report and continue, or hang the whole reactor until the
# evaluator's outer timeout.  Bound the evaluator-owned await instead, so a
# correct implementation still observes "boom" immediately while an incorrect
# implementation becomes a deterministic failing test after ten seconds.
# Applied to every checkpoint whose tree carries the test (not just M016.1):
# the hazard travels with the test file, and gating on one milestone id left
# identical hanging implementations measured at M016.1 but zeroing whole
# cells at M003.3/M025 (kimi-k3 2026-07-18 incident).
if [[ -f "$mutiny_client_calls_test" ]]; then
    mutiny_method=$(
        sed -n \
            '/void testOneToOneThrowsErrorWithMutinyAwait()/,/^[[:space:]]*@Test/p' \
            "$mutiny_client_calls_test"
    )
    if grep -Fq 'response.await().indefinitely();' <<<"$mutiny_method"; then
        sed -i \
            '/void testOneToOneThrowsErrorWithMutinyAwait()/,/^[[:space:]]*@Test/ {
                s/response\.await()\.indefinitely();/response.await().atMost(Duration.ofSeconds(10));/
            }' \
            "$mutiny_client_calls_test"
    fi

    mutiny_method=$(
        sed -n \
            '/void testOneToOneThrowsErrorWithMutinyAwait()/,/^[[:space:]]*@Test/p' \
            "$mutiny_client_calls_test"
    )
    if ! grep -Fq 'response.await().atMost(Duration.ofSeconds(10));' <<<"$mutiny_method"; then
        echo "ERROR: Mutiny negative-path await is not bounded" >&2
        exit 50
    fi
    if grep -Fq 'response.await().indefinitely();' <<<"$mutiny_method"; then
        echo "ERROR: Mutiny negative-path test still contains an indefinite await" >&2
        exit 51
    fi

    echo ">>> Dubbo Mutiny negative-path wait bounded successfully (${MILESTONE_ID:-unknown})"
fi
