#!/usr/bin/env bash
set -euo pipefail

cd /testbed

# Keep this script limited to build/test environment closure. It must never
# alter production Java sources or the benchmark's authoritative test sources.
SPRING6_POM="dubbo-plugin/dubbo-spring6-security/pom.xml"
BASE_SECURITY_POM="dubbo-plugin/dubbo-spring-security/pom.xml"
BASE_SECURITY_TEST="dubbo-plugin/dubbo-spring-security/src/test/java/org/apache/dubbo/spring/security/jackson/ObjectMapperCodecTest.java"
SPRING6_SECURITY_TEST="dubbo-plugin/dubbo-spring6-security/src/test/java/org/apache/dubbo/spring/security/oauth2/DeserializationTest.java"
SECURITY_POM="dubbo-plugin/dubbo-security/pom.xml"
DEPENDENCY_BOM="dubbo-dependencies-bom/pom.xml"

if [[ -f pom.xml && -f "$SPRING6_POM" ]]; then
    if ! perl -0777 -ne '
        exit(m{<profile>(?:(?!</profile>).)*?<id>jdk-version-ge-17</id>
            (?:(?!</profile>).)*?<module>dubbo-plugin/dubbo-spring6-security</module>
            (?:(?!</profile>).)*?</profile>}sx ? 0 : 1)
    ' pom.xml; then
        perl -0777 -i -pe '
            $changed = s{(<profile>(?:(?!</profile>).)*?<id>jdk-version-ge-17</id>
                (?:(?!</profile>).)*?<modules>)}
                {$1 . "\n        <module>dubbo-plugin/dubbo-spring6-security</module>"}sex;
            die "jdk-version-ge-17 profile/modules block missing\n" unless $changed;
        ' pom.xml
    fi
fi

# The evaluator restores the authoritative END tests but intentionally does
# not overwrite agent manifests with END POMs.  Keep that source-authority
# boundary while supplying the test-only dependency closure required by the
# restored ObjectMapperCodecTest.  Raw M001.2 END declares this exact
# dependency; adding it at test scope neither changes the produced artifact nor
# restores any ground-truth implementation.
if [[ -f "$BASE_SECURITY_POM" && -f "$BASE_SECURITY_TEST" ]] &&
    grep -q 'org.springframework.security.oauth2.client' "$BASE_SECURITY_TEST" &&
    ! grep -q '<artifactId>spring-security-oauth2-client</artifactId>' "$BASE_SECURITY_POM"; then
    perl -0777 -i -pe '
        $dependency = qq{
    <!-- evaluator-owned dependency closure for restored END tests -->
    <dependency>
      <groupId>org.springframework.security</groupId>
      <artifactId>spring-security-oauth2-client</artifactId>
      <scope>test</scope>
      <optional>true</optional>
    </dependency>
};
        # Consume the indentation of the original closing tag.  Leaving those
        # spaces behind creates a whitespace-only line that Dubbo Spotless
        # rejects late in the reactor, skipping every following module.
        $changed = s{(?:^[ \t]*\n)*^[ \t]*</dependencies>}
            {$dependency . "  </dependencies>"}me;
        die "base Spring Security dependencies block missing\n" unless $changed;
    ' "$BASE_SECURITY_POM"
fi

# M001.2's legacy image hook migrates dubbo-security from the unavailable
# jdk15on BouncyCastle artifacts to jdk18on.  Snapshot manifest restoration
# happens after that hook and can put the agent BOM back, leaving the
# evaluator-modified consumer without version management.  Reapply the matching
# BOM half of the image-owned migration; never add or change Java code.
if [[ -f "$SECURITY_POM" && -f "$DEPENDENCY_BOM" ]] &&
    grep -q '<artifactId>bcprov-jdk18on</artifactId>' "$SECURITY_POM"; then
    sed -i -E \
        's#<bouncycastle-bcprov_version>[^<]+</bouncycastle-bcprov_version>#<bouncycastle-bcprov_version>1.81</bouncycastle-bcprov_version>#g' \
        "$DEPENDENCY_BOM"
    # Some cumulative agent snapshots carry a second legacy property.  The
    # image hook rewrites those managed artifactIds to jdk18on as well, so a
    # stale 1.70 value would create a duplicate, unresolvable jdk18on entry.
    sed -i -E \
        's#<bouncycastle-jdk15on_version>[^<]+</bouncycastle-jdk15on_version>#<bouncycastle-jdk15on_version>1.81</bouncycastle-jdk15on_version>#g' \
        "$DEPENDENCY_BOM"
    sed -i \
        's/bcprov-jdk15on/bcprov-jdk18on/g; s/bcpkix-jdk15on/bcpkix-jdk18on/g' \
        "$DEPENDENCY_BOM"
    perl -0777 -i -pe '
        s{<dependency>\s*<groupId>org\.bouncycastle</groupId>\s*
          <artifactId>bcprov-ext-jdk1[58]on</artifactId>.*?</dependency>\s*}{}gsx
    ' "$DEPENDENCY_BOM"

    # The agent may legitimately retain a 3.3.3 root POM while the
    # milestone-owned hook above migrates this consumer to jdk18on. Maven
    # resolves imported BOMs while building the project model, before the
    # reactor's rewritten BOM can repair that cross-vintage import. Pin the
    # exact version owned by the same environment migration on the two
    # migrated consumer edges so model construction remains self-consistent.
    perl -0777 -i -pe '
        s{(<dependency>\s*<groupId>org\.bouncycastle</groupId>\s*
           <artifactId>(?:bcprov|bcpkix)-jdk18on</artifactId>)
           (?!\s*<version>)}
          {$1 . "\n      <version>1.81</version>"}gsex
    ' "$SECURITY_POM"
fi

# DeserializationTest is an authoritative END test grafted by the evaluator.
# Its Spring test harness and Dubbo bootstrap are supplied by test-scoped
# dependencies in the raw M001.2 END POM.  Preserve the agent's production POM
# while restoring only those test harness edges when the snapshot omitted them.
if [[ -f "$SPRING6_POM" && -f "$SPRING6_SECURITY_TEST" ]]; then
    spring6_test_dependencies=""
    if grep -q 'org.springframework.boot.test.context.SpringBootTest' "$SPRING6_SECURITY_TEST" &&
        ! grep -q '<artifactId>spring-boot-starter-test</artifactId>' "$SPRING6_POM"; then
        spring6_test_dependencies+=$'\n    <!-- evaluator-owned Spring Boot harness for restored END tests -->
    <dependency>
      <groupId>org.springframework.boot</groupId>
      <artifactId>spring-boot-starter-test</artifactId>
      <version>${spring-boot-3.version}</version>
      <scope>test</scope>
      <optional>true</optional>
      <exclusions>
        <exclusion>
          <groupId>ch.qos.logback</groupId>
          <artifactId>logback-classic</artifactId>
        </exclusion>
      </exclusions>
    </dependency>\n'
    fi
    if grep -q 'org.apache.dubbo.config.bootstrap.DubboBootstrap' "$SPRING6_SECURITY_TEST" &&
        ! grep -q '<artifactId>dubbo-config-spring6</artifactId>' "$SPRING6_POM"; then
        spring6_test_dependencies+=$'\n    <!-- evaluator-owned Dubbo bootstrap harness for restored END tests -->
    <dependency>
      <groupId>org.apache.dubbo</groupId>
      <artifactId>dubbo-config-spring6</artifactId>
      <version>${project.parent.version}</version>
      <scope>test</scope>
      <optional>true</optional>
    </dependency>\n'
    fi
    if [[ -n "$spring6_test_dependencies" ]]; then
        SPRING6_TEST_DEPENDENCIES="$spring6_test_dependencies" perl -0777 -i -pe '
            $changed = s{(?:^[ \t]*\n)*^[ \t]*</dependencies>(?!.*</dependencies>)}
                {$ENV{SPRING6_TEST_DEPENDENCIES} . "  </dependencies>"}mse;
            die "Spring 6 Security dependencies block missing\n" unless $changed;
        ' "$SPRING6_POM"
    fi
fi

echo ">>> Evaluation Maven closure applied successfully"
