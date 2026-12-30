## Task Description
Update `isobar`, the Python library for algorithmic musical composition, to restore a deferred tonal transformation and retire implicit Pattern arithmetic. Patterns must remain lazy streams of notes, durations, rests, and other values that can be composed through explicit generators and transformations and scheduled on a Timeline.

Round one implemented the original task except for `PMidiNoteToFrequency(pattern)`. Implement that original requirement now. Its dependencies—including `PSequence`, `PDegree`, `PDict`, and the scalar MIDI-to-frequency utility—remain available and must continue working.

Separately, remove the seven public binary arithmetic operators on Pattern instances. This focused removal must not disable explicit numeric generators, Pattern-valued numeric arguments, tonal transformations, or scheduling. Retained features must operate on resolved numeric values rather than depend on the retired Pattern arithmetic interface.

The environment is offline. Do not install dependencies or access the network. Keep the package importable without audio or MIDI hardware.

## Requirement Changes
Restore `PMidiNoteToFrequency(pattern)` as a top-level public Pattern API:

- Accept a scalar MIDI note number or a Pattern producing MIDI note numbers. A scalar acts as an infinite constant.
- Resolve embedded input lazily, advancing it exactly once per requested output. Construction must not advance it.
- Convert numeric pitches to Hz using `440.0 * 2.0 ** ((note - 69) / 12.0)`. Preserve fractional MIDI pitches rather than rounding them.
- Pass `None` through as a rest and continue processing subsequent input values.
- Preserve finite exhaustion: bare `next()` raises `StopIteration` when the input ends, while `nextn(k)` returns only the available values.
- Support explicit composition, including conversion of `PDegree` output and use as a value inside `PDict`, without requiring Pattern arithmetic.

Only this wrapper was deferred. The standalone conversion utilities and all other original requirements remain active.

Retire `+`, `-`, `*`, `/`, `//`, `%`, and `**` on public Pattern instances. For each operator, evaluating a Pattern with an integer or floating-point scalar in either operand order, or evaluating two Patterns together, must raise built-in `TypeError`. This includes reflected operations and ordinary finite `PSequence` operands.

Rejection must occur during expression evaluation. Returning a stream that fails only during iteration is insufficient. Elementwise arithmetic streams, scalar broadcasting, and paired-operand truncation are no longer provided through these operators. No particular exception message is required.

The removal covers exactly these seven binary operators and their reflected forms. Unary operations, comparisons, and bitwise operators are outside this change. Direct construction of arithmetic-helper classes is also outside scope; no new contract for those helpers or particular internal special-method layout is required.

## Features to Preserve
Preserve all other original library requirements, especially these adjacent boundaries:

- Patterns remain iterators. `PSequence` retains finite and indefinite repetition, empty-input termination, partial consumption, and tuple-valued elements. `nextn(k)` collects up to `k` values without raising on early exhaustion; a subsequent bare `next()` still raises at exhaustion. `None` remains a valid rest, not an exhaustion marker.
- Explicit numeric generators retain scalar and Pattern-valued arguments where originally specified. Construction does not advance their numeric inputs. `PSeries`, `PRange`, and `PGeom` resolve current starts to numeric values and apply accumulated steps or multipliers. Retain Pattern-valued steps, end bounds, multipliers, and lengths where applicable. Series and geometric lengths remain item counts rather than per-output value streams. Preserve finite progression and end-exclusive ascending and descending ranges.
- `PBrown` retains scalar or Pattern-valued start, step, minimum, and maximum arguments. Construction does not advance them; each output resolves each current argument once and emits a numeric bounded-walk value. Clamp outputs to the current resolved bounds, including with changing starts and nonzero steps. Preserve finite input exhaustion, seeded progression, and reset/replay. Retain the walk's accumulated displacement, including displacement caused by clamping: a zero step follows the current resolved start when no clamp-induced displacement has accumulated, but does not itself clear previous displacement.
- `PArrayIndex` retains per-step index resolution, resolution of a selected Pattern element to its current value, and a rest for a `None` index. `PDict` advances Pattern-valued entries, retains scalar and `None` entries, and ends when a contained Pattern ends.
- `PDegree(pattern)` retains default major-scale mapping, octave wrapping, negative degrees below the tonic, and rest propagation. `PFilterByKey` replaces out-of-key notes with rests without dropping positions. `PNearestNoteInKey` selects the nearest in-key note, choosing the lower note on a tie and preserving rests. Retain scalar and Pattern-valued key inputs, including nonzero tonics and octave-boundary cases.
- Standalone `midi_note_to_frequency` and `frequency_to_midi_note` continue to pass `None` through. Preserve note-name conversion conventions: middle C is MIDI 60 and `C4`; MIDI 0 is `C-1`; A4 is MIDI 69 and 440 Hz.
- Retain the remaining original generators and transformations, including concatenation, looping, ping-pong traversal, creeping windows, stuttering, subsequences, interpolation, references, impulses, seeded stochastic patterns, L-system generation, and Markov transitions. Preserve original music-theory helpers, public exceptions, and seeded reset/replay behavior where required.
- Preserve offline Timeline scheduling, tempo, tick advancement, track completion, and `stop_when_done` behavior. Keep note and degree events, duration, transpose, octave offsets, rests, and default event values working. `DummyOutputDevice` must continue recording timed note-on and note-off events without hardware.

Do not remove unrelated public exports or broaden the arithmetic retirement into restrictions on valid explicit composition.

## API Contract
Use the existing public package interface, including `import isobar as iso`. Export `iso.PMidiNoteToFrequency(pattern)` alongside the retained APIs. The restored wrapper does not require a shorthand alias or a particular internal module organization.

For any retired operator `OP`, `pattern OP scalar`, `scalar OP pattern`, and `pattern OP pattern` must raise built-in `TypeError` immediately, rather than fail during `next()`, `nextn()`, or `list()`.

Retain the established constructors and their meanings, including `PSequence(values, repeats=None)`, `PSeries(start=0, step=1, length=None)`, `PRange(start=0, end=None, step=1)`, `PGeom(start=1, multiply=2, length=None)`, and `PBrown(initial_value, step, min, max)`. Explicit numeric generation is independent of the removed binary operator interface.

The restored MIDI-to-frequency wrapper follows the same iterator, rest, and exhaustion conventions as other Patterns and agrees numerically with the standalone scalar conversion. Existing Timeline, event-constant, music-theory, and output-device interfaces remain unchanged.
