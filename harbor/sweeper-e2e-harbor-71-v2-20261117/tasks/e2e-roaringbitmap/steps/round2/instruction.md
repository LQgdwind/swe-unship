## Task Description

Retire complemented union from the public `io.chunkbits.ChunkBitmap` API. The library is moving toward explicit set construction: callers should construct their intended universe explicitly and combine it using retained set operations, rather than implicitly expanding a universe by complementing another operand.

This is a capability deletion, not a repair or redesign of bitmap algebra. Keep both existing public `orNot` signatures available so existing Java callers continue to compile, but make the retired operations reject calls with `java.lang.UnsupportedOperationException`. The relevant public declarations are in `src/io/chunkbits/ChunkBitmap.java`.

Keep the change confined to these two entry points. Ordinary union, difference, explicit range toggling, and range construction and removal remain supported.

## Requirement Changes

The instance method `orNot(ChunkBitmap other, long rangeEnd)` must no longer perform complemented union. For non-null, distinct operands and a valid positive bound, it must throw `UnsupportedOperationException` without changing the contents of either the receiver or the other bitmap.

The static method `ChunkBitmap.orNot(ChunkBitmap a, ChunkBitmap b, long rangeEnd)` must likewise reject complemented union with `UnsupportedOperationException`. For non-null operands and a valid positive bound, neither input may change. This includes calls where both static arguments refer to the same bitmap. The static method must not return a result bitmap or use an empty result to indicate that the capability is unavailable.

Rejection is required even when performing the former operation would not have changed the receiver's set. Operand contents and the arrangement of occupied chunks must not turn the retired operation into a successful call. No particular exception message is required.

This change introduces no contract for null arguments, invalid or nonpositive bounds, or exception precedence for those excluded inputs. It also introduces no new instance self-call contract. Do not extend the retirement to other public classes or to their similarly named operations merely because they share complement-related machinery.

## Features to Preserve

Preserve the existing behavior of APIs other than the retired `ChunkBitmap.orNot` operations. In particular:

- Ordinary static and in-place `or` remain set union. Static union returns a new bitmap without changing either input; in-place union updates the receiver.
- Static and in-place `andNot` remain ordinary left difference, not retired complement operations. Static difference leaves both inputs unchanged.
- `flip(long start, long end)` remains an explicit half-open range toggle: present values become absent and absent values become present within the interval. Toggling the same interval twice restores the original set, including when starting from an empty bitmap.
- `bitmapOfRange(long start, long end)` continues to construct the half-open interval, including intervals spanning chunk boundaries. For valid bounds, an interval with `start >= end` produces an empty bitmap.
- `remove(long start, long end)` continues to remove exactly the half-open interval, including across chunk boundaries, retaining values outside it.

Retain the existing construction, membership, cardinality, unsigned ordering, iteration, rank/select, navigation, range-consumer, cloning, equality, and optimization APIs. Retained range operations and run-representable set operations must keep their existing observable run-compression behavior; retiring complemented union is not a reason to disable explicit complementing through `flip` or other retained functionality.

Keep the existing semantic boundaries of `RangeIndex`, buffer-backed bitmaps, aggregation helpers, bitmap writers, `ChunkBitSet`, `BitSetUtil`, representation analysis, serialization, and the 64-bit variants. Their current query results, supported workflows, ordering modes, serialization interoperability, and error behavior are outside this retirement. This task does not require broader support or new behavior in those APIs.

## API Contract

The following declarations must remain public and callable with their existing parameter and return types:

- `public void orNot(ChunkBitmap other, long rangeEnd)` on `io.chunkbits.ChunkBitmap`.
- `public static ChunkBitmap orNot(ChunkBitmap a, ChunkBitmap b, long rangeEnd)` on the same class.

Within the rejection scope described above, both methods terminate by throwing `java.lang.UnsupportedOperationException`; neither completes successfully. Operand contents after the exception must equal their pre-call contents. This guarantee covers all values in each operand, not just values below `rangeEnd`, and applies to the single shared input when static operands alias.

Retained static `or(ChunkBitmap, ChunkBitmap)` and `andNot(ChunkBitmap, ChunkBitmap)` return `ChunkBitmap` results. Their instance counterparts return `void`. Range construction returns `ChunkBitmap`; instance range toggling and removal return `void`. Preserve the existing range-validation boundaries of those retained APIs without importing a new validation or exception-precedence rule into the retired methods.

Content observation remains unchanged: `toArray()` returns an `int[]` containing the set's values in unsigned ascending order. No replacement API, new exception type, or additional runtime dependency is required.
