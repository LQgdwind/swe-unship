## Task Description

Retire Mobly's context-manager synchronization convenience API while preserving explicit synchronization through BaseTestClass.synchronized_step. A with-block can suggest synchronization around an entire block, although synchronized_context previously synchronized only on entry. Callers must now express synchronization explicitly before an ordinary block.

Keep synchronized_context available as a migration-rejection boundary rather than removing the attribute or context-manager interface. Preserve grouped execution, runtime device context, lifecycle hooks, participant-specific reporting, and the explicit barrier API.

## Requirement Changes

BaseTestClass.synchronized_context(self, name, timeout=None) remains callable and returns a context manager. Construction succeeds. Entering the context raises the existing mobly.signals.TestError before the body executes and without performing a synchronization rendezvous. Its details contain the literal substring synchronized_step; no other exact diagnostic wording is required.

Entry rejection applies in no-entry, implicit, and explicit test execution, group_setup, and group_teardown. Each explicit participant rejects independently without waiting for another participant to attempt entry. Default, positive, zero, and negative timeouts all reject on entry. In particular, negative context timeouts produce TestError rather than the former ValueError. Preserve entry rejection from global and class lifecycle hooks with the same exception family and replacement diagnostic.

An uncaught rejection in group_setup creates a group_setup TestError record, suppresses that group's test bodies, still runs its ordinary group_teardown, and permits unaffected groups to continue. An uncaught rejection in group_teardown creates its named TestError record without removing or changing completed passing test records. Catching rejection within a test permits normal surrounding completion.

## Features to Preserve

Retain every unretired original scored assertion and the selected execution and synchronization boundaries below. The original round-one task remains unchanged.

Keep synchronized_step rendezvous among all participants of the current explicit group. Identical names in different instances, groups, or hook/test scopes must not couple execution. Reuse after completion creates another rendezvous, including repeated checkpoints in one method and reuse across methods. Calls in group hooks remain nonblocking; valid calls in implicit and no-entry test methods remain immediate no-ops. Retain rejection of synchronized_step calls from global_setup, global_teardown, setup_class, and teardown_class, including the required synchronized_step diagnostic. Preserve timeout validation, waiter release, failure cleanup, and diagnostics identifying the barrier name. Retain the original phase exclusions: device context and synchronized_step are unavailable in setup_test and teardown_test.

Preserve execution modes and device context:

- With no controller entries, execute each selected test once, omit group hooks, and retain global hooks. Empty controller lists do not introduce group-hook calls.
- With entries but no dict containing group, use one default group, invoke its group hooks once, and execute each selected test once total with the first device's context.
- When any dict contains group, group entries by their configured group, defaulting to default. Invoke setup and teardown per group and execute tests concurrently once per participant. Result records keep the original method name without participant suffixes.
- Retain raw configuration-entry execution when no controller is registered and the original successful 1:1 registered-device workflow. Group and ID metadata come from configuration entries; missing group and ID values default to default and None, and non-dict entries use those defaults.
- Group hooks receive their device lists and use the first device's context. Explicit test methods use the executing participant's context; implicit methods use the first device. Preserve unavailable-context rejection without entries and in the supplied global/class lifecycle cases, using AttributeError or RuntimeError. Preserve the original exclusion of device-context access from setup_test and teardown_test.
- Expectation failures remain attributed to the participant that produced them, preserving details and extras without contaminating another participant's passing record.

Preserve lifecycle ordering and failure handling. Global setup failure records its error, prevents tests, and still runs global teardown. Group setup error or False suppresses that group's tests, retains its teardown, and allows unaffected groups to continue. Group teardown runs after test failure, and teardown errors do not hide completed test outcomes. Existing class lifecycle, test selection, cleanup, result, and abort behavior remain unchanged.

## API Contract

- BaseTestClass.synchronized_context(self, name, timeout=None) returns a context manager whose entry raises mobly.signals.TestError with synchronized_step in its details. Construction succeeds for default, positive, zero, and negative timeouts; the body never starts and no rendezvous occurs.
- BaseTestClass.synchronized_step(self, name, timeout=None) retains its interface and required synchronization behavior. Its successful return value is unspecified. None permits an unbounded wait where rendezvous is required. Negative timeouts raise ValueError; zero raises TestError. Timeout or failure releases waiters, cleans up the barrier, and raises TestError mentioning name.
- `BaseTestClass.run(self, test_names=None)` continues returning records.TestResult with existing selection, participant execution, result categories, and lifecycle error reporting.
- current_device, current_device_id, global_setup(self), group_setup(self, devices), group_teardown(self, devices), and global_teardown(self) retain their interfaces and the preservation boundaries stated above. Preserve the unchanged original per-test-hook exclusions.

Migration consists of calling synchronized_step(name, timeout=...) explicitly before an ordinary block. This retirement adds no block-exit synchronization.