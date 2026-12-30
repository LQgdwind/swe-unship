## Task Description
Restore the original `ServiceAccountWithGroup` monitor deferred from round one, and change `kcwarden review` from an effective-entitlement report into a direct-assignment inventory.

Round one retained shared realm parsing, configuration, and the other auditors and monitors. Round two must implement the delayed group-membership monitor through the existing `audit` command. This restoration is independent of the review change: group membership must remain auditable even though group-derived access will no longer populate review cells.

Operators need to identify assignments editable directly on a service account without confusing them with composite-derived or group-derived access. Keep the existing review command, input format, and CSV structure. Effective-access detection remains available through `audit`; do not reduce its role-resolution capabilities.

## Requirement Changes
Restore `ServiceAccountWithGroup` with its original configured behavior:

- Each configuration entry supplies `group` (a group path or regex) and `allow_no_group` (a boolean), together with the common monitor fields `allowed`, `severity`, and optional `note`.
- Flag service accounts belonging to a matching group, using the existing exact/regex matching rules. Also flag accounts with no group memberships when `allow_no_group` is false. An unrelated, nonempty membership does not satisfy the monitored-group condition.
- Apply exact and regex `allowed` exceptions to service-account usernames.
- Honor the configured severity, inclusive minimum-severity filtering, and existing note handling.
- Report each matching service account at most once across matching configuration entries, not once per rule or matching membership.
- Remain inactive without enabling configuration, with an empty configuration, or with only template/dummy entries. Selecting the monitor by name alone must not activate unconfigured rules.
- Preserve disabled-object handling: configured audits include disabled objects by default. The existing `--ignore-disabled-clients` option excludes service accounts associated with disabled clients.

For review, determine each role/account cell exclusively from that account’s explicit assignments:

- For a realm role, emit `role` exactly when its name appears in the account’s `realmRoles`.
- For a client role, emit `role` exactly when its name appears in the account’s `clientRoles` list under the role’s owning client. An assignment under another client must not populate an identically named role’s row.
- Otherwise, emit an empty string.

Do not populate constituent-role cells by expanding composites, whether one-level, recursive, or crossing realm/client role namespaces. An explicitly assigned composite keeps its own `role` cell, but its members remain empty unless independently assigned.

Group grants must not populate review cells, including direct group grants, ancestor-group inheritance, and composites granted to groups, for both realm and client roles. Review must never emit `group`. When an account receives the same role directly and through a group, its cell is `role`.

Continue accepting valid exports containing composites, nested groups, and membership paths. Do not introduce a replacement effective-entitlement mode. These changes concern review’s observable CSV cells; no internal call sequence is prescribed, and no new malformed-input diagnostics, exception types, or cycle-handling requirements are introduced.

## Features to Preserve
Keep the review matrix complete and recognizable:

- The header begins with the literal `role`, followed by one column per supplied service-account username: users whose `serviceAccountClientId` is non-null.
- Include one row per supplied realm or client role. Use `realm.<roleName>` for realm roles and `<clientName>.<roleName>` for client roles.
- Place realm-role rows before client-role rows. No additional ordering guarantee is required within either category.
- Preserve role rows and service-account columns even when they have no direct assignments. Accounts with empty assignments remain visible with empty cells; removing inferred access must not hide rows or columns.
- Preserve positive direct realm-role and client-role assignments, including client ownership boundaries.
- Writing to an output file must produce the same parsed matrix as writing to stdout for the same input. Byte-for-byte CSV formatting equivalence is not required.

Keep effective-access auditing separate from the new inventory semantics. In particular, `ServiceAccountWithSensitiveRole` must continue detecting roles obtained directly, through recursive composites, and through group membership and ancestor inheritance. This includes a child-group member inheriting a monitored leaf role from a parent’s composite grant. Preserve `ServiceAccount` findings and `additional_details.matched_by` values of `role` or `group`. Report each matching account once across resolution paths, including simultaneous direct and group access; no new attribution-precedence rule is imposed.

All other existing auditor and monitor behavior, configuration conventions, finding schemas, severity handling, report formats, and CLI behavior remain unchanged. Preserve the offline, read-only boundary: do not contact network services or modify the input realm export.

## API Contract
Keep the installed `kcwarden` console entry point and the documented commands:

- `kcwarden review <input_file> [-o <path>]` reads a realm-export JSON file and produces the direct-assignment CSV described above. `-o` / `--output` selects a file; the default is stdout. Successful review exits `0` and produces parseable CSV.
- `kcwarden audit <input_file> [options]` retains its existing options, including `-c` / `--config`, `--auditors`, `--format`, `--min-severity`, output selection, disabled-client exclusion, and `--fail-on-findings`.

Enable the restored monitor using the existing YAML configuration structure: a `monitors` entry with `monitor: ServiceAccountWithGroup` and a `config` list of rules. It must be selectable by the exact auditor name `ServiceAccountWithGroup` through `--auditors`, subject to its configuration requirement.

Restored findings use the existing Result schema, including `entity`, `entity_type`, `reporting_auditor`, `severity`, descriptions, reference, and `additional_details`. For this monitor, `entity` identifies the service-account username, `entity_type` is `ServiceAccount`, and `reporting_auditor` is `ServiceAccountWithGroup`.

Minimum-severity filtering remains inclusive. Audit normally exits `0` even when findings exist; with `--fail-on-findings`, retain exit status `42` when findings remain after filtering.
